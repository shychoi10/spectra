# Directory organization and cleanup

**English** · [한국어](../../../../../../../scripts/common/corpus-collection/docs/cleanup-guide.md)

> Use this guide to place and name new files and directories and clean up duplicates. **[directory-structure.md](directory-structure.md) defines the layout. This guide explains how to maintain it.**

Paths such as `src/`, `data/`, and `logs/`, and the working directories of commands, are relative to the collection subproject `scripts/common/corpus-collection/`. From the SPECTRA repository root, run `cd scripts/common/corpus-collection` first. Follow the root `CLAUDE.md` for repository-wide rules.

## 1. Where to put a new file or directory

```
Before creating a file:
  1. Identify the category (emails, meetings, change-requests, specs, or other).
  2. Identify the working group (WG) and its TSG.
  3. Identify the data stage (data_raw or data_processed).
     Extraction is on demand. See §10.
  4. Log? Use logs/{the same path pattern}/.
  5. Script? Use src/scripts/{category}/...
  6. Document? Use docs/{tsg_group}/, or docs/ itself for a cross-group document.
```

## 2. Paths to avoid

| Incorrect | Correct |
|---|---|
| `plenary/data/data_raw/...` | `data/data_raw/{cat}/plenary/{WG}/...` |
| `data/data/data_raw/...` (duplicated directory) | `data/data_raw/...` |

## 3. Use paths in code

### Python scripts

```python
# Recommended: Use the shared path helpers.
from common import data_raw_path, log_path
emails_dir = data_raw_path("emails", "RAN1")    # auto: tsg_ran

# Include the TSG even when constructing the path directly.
from common import get_tsg_group
tsg = get_tsg_group(wg)
path = Path(f"data/data_raw/emails/{tsg}/{wg}/")

# Incorrect: The path omits the TSG.
path = Path(f"data/data_raw/emails/{wg}/")  # TSG missing
```

### Shell scripts

```bash
# Resolve the TSG directory.
get_tsg() {
  case "$1" in
    RAN[1-5]) echo "tsg_ran";;
    TSG_*) echo "plenary";;
  esac
}
tsg=$(get_tsg "$wg")
find "data/data_raw/emails/$tsg/$wg/..."
```

## 4. Add a category, WG, or TSG

### Add a WG

1. In `src/scripts/emails/common.py`:
   - Add the WG to `WG_LIST_NAMES`.
   - Add its mapping to `RAN_WGS`, `PLENARY_WGS`, or a new group set, and to `get_tsg_group()`.
2. Add the starting email archive code to `NR_START_ARCHIVES` in the shared `scripts/common/common/email_message_index.py`. Check the WG's list URL and collection start date.
3. Check each runner's WG choices, path functions, and filters. Verify collection through downstream use with a small sample. Scripts create directories when they run.

### Add a category (for example, presentations)

1. Keep the `data/data_raw/presentations/{tsg_group}/{WG}/` pattern.
2. Use `data/data_processed/presentations/...` for pipeline outputs, when applicable.
3. Use `logs/presentations/{tsg_group}/{WG}/` for logs.
4. Put scripts under `src/scripts/presentations/`.
5. Put the guide under `docs/`, either `docs/{tsg_group}/presentations.md` or a cross-group guide.

## 5. Periodic checks (monthly recommended)

```bash
# A. References to former paths
rg -n "data/data_raw/(emails|meetings|change-requests|specs)/(RAN[1-5]|TSG_)" src/ | rg -v "tsg_|plenary/"
# Expect no results.

# B. References to a separate root
rg -n -F "plenary/data" src/
# Review each match in executable code. In docs/, distinguish historical notes from examples of disallowed paths.

# C. Duplicated directory levels
ls data/data/ 2>/dev/null  # This path should not exist.

# D. Empty files
find docs -size 0 -name "*.md"  # Expect no results.

# E. Check all WG locations
python3 -c "
import sys; sys.path.insert(0, 'src/scripts/emails')
from common import data_raw_path, WG_LIST_NAMES
missing = [wg for wg in WG_LIST_NAMES if not data_raw_path('emails', wg).exists()]
print('missing:', missing)
"
```

## 6. Where to document changes

| Type | Location |
|---|---|
| Collection project overview | `docs/README.md` |
| Directory layout reference | `docs/directory-structure.md` |
| Current data status | `docs/data-status-report.md` |
| Operational rules (this document) | `docs/cleanup-guide.md` |
| Cross-WG category guides | `docs/emails.md`, `docs/specs/release-aware-collection.md`, and §10 of this guide |
| TSG-specific guides | `docs/{tsg_ran,plenary}/README.md` and descendants |

### Avoid duplication

- Use the established locations for new `.md` files instead of adding arbitrary files to the `docs/` root.
- Keep shared explanations in category guides. TSG guides cover group-specific details.
- Put specification collection guides inside `docs/specs/`, without creating `docs/specs_*` directories.

## 6b. Naming and placement rules

> This section expands the file management rules in COLLECTION_RULES.md. Use these locations and naming conventions for new files.

### Placement

| Type | Location | Examples |
|---|---|---|
| Standard metadata files | Root only | `COLLECTION_RULES.md`, `README.md`, `pyproject.toml`, `uv.lock`, `.gitignore` |
| Documents (.md) | Under `docs/` | `docs/specs/release-aware-collection.md` |
| Reusable scripts | `src/scripts/{category}/` | `src/scripts/specs/collect_release_finals.py` |
| One-off analysis scripts | `/tmp/`, outside the repository | `/tmp/check_xxx.py` |
| WG pipeline logs | `logs/{category}/{tsg}/{WG}/` | `logs/emails/tsg_ran/RAN1/...` |
| Multiple-WG or category-level outputs | Directly under `logs/{category}/` | `logs/change-requests/missing_audit_report_*.json`, `aria2c_input_*.txt` |
| Cross-category or one-off audit logs | `logs/audit/` | `logs/audit/specs_release_RAN1_20260609_115213.log` |
| Reference catalogs and indexes | `data/data_raw/{category}/` | `specs/spec_master_list.csv`, `change-requests/portal_data_all_*.json` |
| Reference snapshots and backups | Gzip under `logs/{category}/`, outside data_raw | — |
| Deletion manifest | `logs/audit/` | `logs/audit/deleted_listing_junk_20260602_114727.txt` |
| Temporary working files | `/tmp/` only | — |

### Naming

- **All caps:** Reserve for `COLLECTION_RULES.md` and `README.md`, as required by tooling. Avoid new narrative documents named SESSION_HANDOFF, NOTES, TODO, and similar.
- **Case:** Documents in `docs/` use `lowercase-kebab-case`, e.g. `data-status-report.md`. Code, logs, and data metadata use `lowercase_snake_case`.
- **3GPP identifiers keep uppercase letters:** Examples are WG codes (`RAN1`, `RAN4`), meeting codes (`TSGR4_118`), and specification or TDoc numbers (`38331-i90`). Thus `docs/specs/tsg_ran/RAN1.md` and `logs/.../urls_TSGR4_118.txt` are valid. Lowercase applies to descriptive components we add.
- **No version or status suffixes:** Avoid `_v1`, `-v1`, `_final`, `_old`, `_new`, `_backup`, and `_copy`. Update the current file and record changes in `docs/changelog.md`.
- **Scripts** under `src/scripts/{cat}/`:
  - **Pipeline stage:** `NN[b]_동사구[_tsg].py` (number, optional b, verb phrase, optional TSG). Numbers match execution order and are unique within a category. Do not use the same number for different actions. Use `_ran` for the TSG variant, not `_rans`. The `b` suffix marks a gap-fill variant, e.g. `03b_generate_missing_download_list.py`. Gaps are allowed. Email has no 05 because it was the old orchestrator number.
  - **Standalone verification, collection, or cleanup tool:** `동사_목적어.py` (verb and object) without a number. Examples: `verify_*`, `collect_*`, `sweep_*`, `clean_*`, `download_missing_*`, and `analyze_*`.
  - **Orchestrator:** `run_*.py|sh` without a number, e.g. `run_pipeline.py` or `run_all.py`.
  - **Shared module:** `common.py` or `{scope}_common.py`.
  - `verify_workspace_conventions.py` checks unique numbering and plural suffixes.
- **“Last updated” headers:** Use a date header only in the status snapshot `data-status-report.md`, where the date is part of the content. Keep dates out of rules and guides and use the changelog for history.
- **Logs and audits:** Separate timestamped run outputs from current state.
  - **Run outputs** (audit reports and execution records directly under `logs/{cat}/`, `logs/audit/`, or `logs/cron/`): `{작업}_{범위}_{YYYYMMDD_HHMMSS}.{log|json|jsonl|txt|csv}`, with optional `.gz`. Include both timestamp and extension.
  - **Current state** (per-WG manifests and stage state under `logs/{cat}/{tsg}/{WG}/`, rewritten each run): Use a stable filename without a timestamp and with an extension, e.g. `meeting_list.txt`, `aria2c_input_missing_wg.txt`, or `08_build_threads.json`. This prevents accumulation for every run.
  - Exceptions include append-only files (`logs/cron/changes_summary.txt`) and files inside timestamped directories (`logs/cron/runs/portal_weekly_{ts}/`).
- **Deletion manifest:** `deleted_{대상}_{YYYYMMDD_HHMMSS}.txt`.

### Keep the repository lean

- Update `docs/data-status-report.md` to record current status rather than writing a new file.
- Add change history to `docs/changelog.md`.
- Use session memory for continuity, not handoff documents in the repository.
- Create new `.md` or `.py` files when they are reusable or requested by the user. Otherwise, update an existing file or work in `/tmp`.

### Maintain logs/audit/

- Follow the naming rules above. Add `.log` to still-needed legacy files without an extension.
- Keep one-off work files (`/tmp/*.py`, `/tmp/*.json`) in the temporary directory.

### Clean up temporary and cache files periodically

```bash
# Python bytecode cache is recreated at runtime or compilation.
find src -type d -name __pycache__ -prune -exec rm -rf {} +
# macOS metadata can be introduced when extracting archives.
find data -name '.DS_Store' -type f -delete
```

- `py_compile` writes bytecode even with `-B`. To validate syntax without a cache, read the file and run `ast.parse()` or in-memory `compile()`.
- Add timestamps to per-run logs with `..._{datetime.now().strftime("%Y%m%d_%H%M%S")}...`. Use stable names for current-state and append-only files as described above.

## 6c. Classify meeting Report/ files (Rule 4 details)

A full FTP download of a meeting's `Report/` folder can include final reports, drafts, and working notes. Retain final reports, the newest draft if no final exists, and the only remaining intermediate records according to the rules below. `src/scripts/meetings/clean_report_dirs.py` applies the classification and deferral rules (dry-run by default, `--apply` to change files, also called by weekly_audit). Before cleanup, inspect the dry run and confirm file purpose, code references, and retention reasons. Keep files whose classification is unresolved.

| Category | Filename pattern | Handling |
|---|---|---|
| **FINAL (retain)** | `*Approved*`, `*_v1xx/_v2xx*` (x is a digit), `*Auto(Generated)?Report*`, or a name containing `report` or `minutes` without draft, interim, or list | **Retain.** Keep all distinct final reports. |
| **DRAFT (delete conditionally)** | `*draft*`, `*skeleton*` | Delete if a final exists. Otherwise retain only the newest by date or version in the filename, never by mtime. |
| **INTERIM (delete conditionally)** | `*ChairmansNotes*`/`*ChairsNotes*`, `Notes of ...CC#N` (conference-call notes), `*conf call*`, `*Email_Approval*notes*` | Delete only when a final exists, since those working notes were incorporated in it. |
| **LIST (delete)** | `*PartList*`/`*ParticipantList*`, `*TDoc_List*`, `*DocList*`, and other ancillary lists | Delete by default, consistent with Rule 4's Tdoclist exclusion. Use `--keep-lists` to retain. |
| **OTHER (retain)** | Files not matched above | Keep for inspection. The runner uses the same retention branch as for final reports. |
| **Retention exception** | INTERIM and LIST only, without FINAL, OTHER, or DRAFT (e.g. emergency e-meetings) | Keep all because they are the only records. If DRAFT exists, apply the newest-draft rule above. |
| Child folders | `Report/History`, `Report/Archive`, `Report/Reports` | Delete directly. |
| Other folders | `Inbox/`, `templates/`, `agenda/`, `LSin/`, `LSout/`, `Tdoclist/`, `Index/`, etc. | Outside collection scope. |

- **Date versus revision conflicts** (a candidate has a higher revision than the newest dated one) or **ties for newest** (including missing date and version) defer cleanup and preserve all drafts. Narrow the draft set only when the newest candidate can be established.
- Classify all files in `Report/`, including DOCX. The former `*.zip`-only pattern missed DOCX skeleton drafts.
- Use these rules for old drafts and revisions of the same report. Keep each distinct final report. Meetings do not have a release subdirectory.
- For data outside collection scope (NR-only or latest-only where applicable), check its role, code references, and retention reasons before cleanup. Keep unresolved files. Move ZIPs directly under meetings (`<meeting>/*.zip`) into `Docs/` only after checking consumer paths and filename collisions.

## 7. Verification tools (Phase 1–3 integrity and missing files)

| Tool | Purpose | Output |
|---|---|---|
| `src/scripts/audit/audit_all_files.py` | CR/Meeting/Spec/Email counts and magic-byte checks | `logs/audit/audit_full_*.json` |
| `src/scripts/audit/verify_workspace_conventions.py` | Audit placement and naming rules (§6b), included in weekly_audit | `logs/audit/workspace_conventions_*.json` |
| `src/scripts/change-requests/verify_pipeline_integrity.py` | CR retention, the 3,000-record cap, and freshness, included in weekly recrawl | `logs/change-requests/pipeline_integrity_*.json` |
| `src/scripts/change-requests/03b_generate_missing_download_list.py` | Detect missing items against portal_data and resolve FTP paths. | `logs/change-requests/{tsg}/{WG}/aria2c_input_missing_*.txt` |
| `src/scripts/specs/verify_completeness_all.py` | Compare all specifications against FTP (Rule 2, release-aware). | stdout |
| `src/scripts/specs/verify_release_finals.py` | Check per-WG release collection structure, ZIP integrity, cover pages, and a completeness sample. | stdout |
| `src/scripts/emails/verify_emails_etsi.py` | Check ETSI listserv archive_code consistency. | `logs/audit/emails_etsi_verify_*.json` |

Keep category-specific checkers in the category directories and cross-category tools in `src/scripts/audit/`. Resolve outputs against this collection directory (`BASE`) rather than the repository root.

### Avoid known verification false positives

1. **Disk layout assumptions.** Current files are under `{meeting}/Docs/`. Some old collections stored ZIPs directly in the meeting directory. Check both during migration or missing-file verification.
2. **URL encoding.** When comparing aria2c inputs with disk paths, decode values such as `%23` (#) and `%20` (space) with `urllib.parse.unquote`.
3. **Extension differs from file format.** Files ending in `.zip` can be 7z (`7z\xbc\xaf\x27\x1c`), RAR (`Rar!`), MS Office (D0 CF 11 E0), or NASCA-DRM (`<## NASCA DRM`). `bad_magic` means the file is not in the expected ZIP format. Identify the actual type before declaring corruption.
4. **Server response versus local corruption.** A portal redirect followed by an FTP 404, zero bytes, or an HTML placeholder needs further comparison. HTTP status and size alone do not establish the cause of corruption.
5. **Allow for NR cutoff uncertainty.** Verify meeting-to-start-date mapping using the ZIP filename year (e.g. `17` in `R1-1700001` means 2017). A hardcoded cutoff may be off by one meeting.
6. **Regex coverage.** `R[1-5P]-\d+` does not match `R5S-`. Comparing sets of file stems can be more accurate.
7. **Multipart TR paths.** Verify consistency of FTP and disk paths for hyphenated TRs.
8. **Reference dataset completeness.** `portal_data_all_ran.json` is the CR reference dataset. Per-release `cr_list.csv` files are derived from it. Include every reference item in comparisons or a retained CR can be misclassified as `extra`.
9. **Zero-byte files are not necessarily local download failures.** Some 3GPP FTP source files are zero bytes. The earlier full check found 72 (68 meetings and four CRs), all HTTP 200 and Content-Length: 0. Check source size using FTP HEAD instead of treating any zero-byte file as corrupt.
10. **Exactly 3,000 CRs for one spec may indicate server-side truncation.** Portal search caps page size at 3,000, even when requested with SelectPageSize=10000. Check for a pagination issue at the cap. Also verify that text POST values actually apply. For fields using Telerik RadComboBox and RadTreeView ClientState such as the Release selector, plain text can be ignored silently, yielding the same results while appearing to filter.

### Recommended verification order

```
1. audit_all_files.py              (Quick counts and magic bytes across categories)
2. verify_completeness_all.py      (Full spec comparison against FTP, including multipart TRs)
3. verify_emails_etsi.py           (ETSI URL: list.etsi.org/scripts/wa.exe?A1=ind{YYMM[A-E]}&L={LIST})
4. verify_pipeline_integrity.py    (CR retention, 3,000-result cap, and freshness)
5. verify_workspace_conventions.py (Placement and naming)
```

See the tool table for output paths. Check each tool's JSON and exit-code support and record empty ranges, sampled scopes, and exclusions along with the result. See the repository-wide [record keeping standard](../../../../../common/standards/record_keeping_standard.md) for retention.

## 8. Migrate existing directories

When moving data into a new layout:

1. **Confirm the scope.** Review file lists, consuming code, symbolic links, and source retention requirements. Identify each destination and possible collisions.
2. **Move using the checked mapping.** Use `mv` on the same filesystem.
3. **Update consumer paths.** Align code, docs, and current-state files. Check actual paths and the order of placeholders.
4. **Verify the move.** Compare file identities, content hashes, symbolic-link targets, and counts with the pre-migration inventory.
5. **Verify execution.** Check modified scripts for syntax and imports and run the applicable validators.
6. **Update canonical docs.** Align README, directory structure, and data status. Record reasons in the existing changelog.

Update this guide's paths and procedures after the migration.

## 9. Scheduled automation (cron)

These scripts can be registered on the collection PC. The daily mail job uses `02b_refresh_message_index.py --recent 2` to refresh the existing message indexes for the two latest archives and retry attachment details. The weekly audit removes Report files according to its cleanup rules and deletes run logs older than 84 days. It is not read-only.

| Script (`src/scripts/cron/`) | Schedule | Behavior |
|---|---|---|
| `daily_etsi_archives.sh` | 06:00 KST daily | Recrawl ETSI WG archives, refresh the two latest indexes, retry attachment details, and download new messages and attachments. |
| `weekly_portal_recrawl.sh` | 02:00 KST Sundays | Recrawl the RAN portal, classify results, compare new CRs, and download in batches. |
| `weekly_audit.sh` | 04:00 KST Sundays | Run audit_all_files, an extraction test on a 9K ZIP sample, a prior-week diff, Report cleanup under Rule 4, verify_workspace_conventions, and deletion of run logs older than 12 weeks. |

The following is a registration example. This directory does not establish the actual crontab or timezone of the collection PC. Jobs follow that PC's cron timezone.

Replace `{COLLECTION_ROOT}` with the actual absolute path to the collection subproject, e.g. `/path/to/spectra/scripts/common/corpus-collection`. The scripts determine the collection root from their own location. Update cron entries when moving the project.

```cron
0 6 * * * {COLLECTION_ROOT}/src/scripts/cron/daily_etsi_archives.sh
0 2 * * 0 {COLLECTION_ROOT}/src/scripts/cron/weekly_portal_recrawl.sh
0 4 * * 0 {COLLECTION_ROOT}/src/scripts/cron/weekly_audit.sh
```

Run results are kept in `logs/cron/runs/{etsi_daily|portal_weekly|audit_weekly}_YYYYMMDD_HHMMSSZ/{run.log, diff.txt, ...}`. `logs/cron/changes_summary.txt` appends a one-line summary and failure status for each run.

Quick inspection:

```bash
tail logs/cron/changes_summary.txt
tail logs/cron/runs/$(ls -t logs/cron/runs/ | head -1)/run.log
```

Operational notes:

- Each script uses `set -u`. It propagates the exit status of a failed child or summary step, but does not roll back writes from multiple steps. If ETSI or the portal refuses requests, inspect the upstream response and follow its retry guidance.
- Manual execution: `bash src/scripts/cron/{스크립트}`. Each job may take 30 minutes to two hours. Consider `nohup` for a background run.
- To turn a job off, use `crontab -e` and comment out its registration line.

## 10. On-demand extraction

> **Policy.** `data/data_extracted/` is a temporary extraction cache made on demand by `src/scripts/extract/`. When done, check which code uses it and whether it must be retained before removing it.

Required rules:

- Keep source ZIP and DOCX files in `data/data_raw/`. Extracted output belongs elsewhere.
- Put extracted files under `data/data_extracted/{cat}/{tsg_group}/{WG}/...`, mirroring raw layout. `/tmp/` is also suitable for a one-off small check.
- Preserve `data/data_processed/`. It holds pipeline outputs (currently emails), not an extraction cache.

| Script (`src/scripts/extract/`) | Purpose |
|---|---|
| `01_extract_all_specs.py` / `02_extract_all_crs.py` / `03_extract_all_meetings.py` | Category extraction drivers for all WGs, with `--wg`, `--glob`, and `--dir-glob` to narrow scope |
| `run_all.py` | Extract all categories, with `--wg` support. |
| `extract_common.py` | Shared path logic, parallel execution, and recursive nested ZIP extraction. Default layout is release-aware. |
| `extract_nested_zips.py` / `delete_extracted_nested_zips.py` | Recursively extract nested ZIPs or remove inner ZIPs only after byte-for-byte comparison of all members and a fresh check immediately before deletion. |
| `retry_failed.py` | Parse failure logs and retry extraction with a 7z fallback for Deflate64 or encoding issues. |
| `verify_all.py` / `verify_nested_zips.py` | Compare RAN2–RAN5 extraction totals and logs with raw files, or verify all nested ZIP members' byte sizes, CRCs, and SHA digests. |
| `nested_zip_verification.py` / `test_nested_zip_verification.py` | Shared byte comparison for the verifier and cleanup script, with regression checks that preserve empty directories, partial extraction, changed output, and unsafe member paths as required. |

Logs: `logs/extract/{cat}/{tsg_group}/{WG}/`.

Known issues:

1. **Nested ZIPs.** TDoc ZIPs often contain more ZIPs. Record recursive extraction success separately from deletion of the inner ZIP. The verifier and cleanup script check size, CRC, and SHA for every member from one extraction batch. Cleanup repeats that check just before deletion.
2. **Deflate64.** Python's `zipfile` does not support it. Use the 7z fallback.
3. **RAR with a ZIP extension.** Some files ending in .zip are actually RAR (v4). Check with `file` before running unrar.
4. **Filename encoding.** Forcing cp437 can corrupt CJK filenames. Check decoded names against the original ZIP metadata.
5. **`__MACOSX/`.** Ignore it during extraction.
6. **Corrupt ZIP files.** Once corruption is established, verify the source URL and download again, for example with aria2c.

For the initial extraction statistics and the history of the `data_extracted/` cleanup, see [changelog.md — current collection and verification procedures](cleanup-guide.md).
