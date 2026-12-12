# Collection subtree rules

**English** · [한국어](../../../../../../scripts/common/corpus-collection/COLLECTION_RULES.md)

> **These rules apply only below this directory.** The layout `data/data_raw/{category}/{tsg_group}/{WG}/`, lowercase `tsg_group`, and WG scope are conventions of this collection subproject. They differ from SPECTRA's repository-wide path grammar (`TREE_LAYOUT` in `scripts/common/common/axis.py`). For repository-wide rules, the root `CLAUDE.md` is the entry point and takes precedence in a conflict.
>
> This page gives mandatory rules and key pointers. See linked documents for operational details.

## Working language (required)

The original working convention for this subtree requires respectful Korean in technical and general responses. Avoid informal speech and Japanese characters or words; for instance, use “글자 깨짐” to describe corrupted text encoding.

---

## Required data-integrity rules

1. **NR-only.** Collection, processing, and analysis cover NR from Rel-15 onward, across all WGs. Earlier LTE material is outside this subtree's scope.
2. **Verified collection completion.** Before marking a selection complete, compare all entries in its crawl or index with the authoritative FTP or portal listing. Use a separately defined small input for installation and functionality tests, and document the scope and results. A sampled check is not proof of full collection. Repair omissions within the selected scope.
3. **Final version per specification release.** Store the final version of each specification for every Rel-15 or later under `{spec_number}/Rel-NN/{spec}-{version}.zip`. Exclude earlier minor editions in a release and pre-NR versions (release code below `f`). See [release-aware collection](docs/specs/release-aware-collection.md) for base-36 release encoding and final-version selection. (`project_release_aware_specs`)
4. **Meeting Docs and final Report only.** Keep the `Docs/` contributions and one final report in `Report/` per meeting. `src/scripts/meetings/clean_report_dirs.py` implements final/draft/interim selection. See [cleanup guide §6c](docs/cleanup-guide.md). The rule for inputs determined to violate this policy is deletion rather than archiving under the active directory tree.

---

## Directory layout

The [directory structure guide](docs/directory-structure.md) defines the full layout and maintenance approach. Use one tree for data and the equivalent structure for logs: `data/data_raw/{category}/{tsg_group}/{WG}/...`.

- Categories are `emails`, `meetings`, `change-requests`, and `specs`.
- `tsg_ran` contains RAN1–5; `plenary` contains TSG_RAN.
- `data_raw` contains the original authoritative inputs, while `data_processed` contains pipeline outputs (currently email) that must be preserved. Both use the same `{cat}/{tsg}/{WG}/` layout. `data_extracted` was a regenerable cache and is not kept between runs. Extract on demand with `src/scripts/extract/`.

Keep originals in `data/data_raw/{cat}/{tsg}/{WG}/`, without separate roots such as `plenary/data/...` or nested `data/data/...`.

Use `from common import data_raw_path, log_path, get_tsg_group` from `src/scripts/emails/common.py`. In a direct f-string, use `get_tsg_group(wg)` to resolve the group.

---

## Pipeline

Find step details under [`docs/tsg/{tsg_group}/{category}.md`](docs/README.md) or [`docs/{category}.md`](docs/README.md).

| Step | Scripts | Outputs |
|---|---|---|
| 1 RAN meetings (SPECTRA build) | [SPECTRA RAN meeting collection guide](docs/tsg_ran/meetings.md) | `data/corpus/tsg/RAN/formal/meetings/{WG}/source/{MEETING}/` |
| 2 CRs | `src/scripts/change-requests/` (01 crawl, 02 classify, 03 list, 04 aria2c; supplements 03b and 04b; validation through `verify_pipeline_integrity.py`) | `change-requests/{tsg}/{WG}/{Rel}/{wg_docs\|TSG}/*.zip` |
| 3 Specifications | `src/scripts/specs/collect_release_finals.py`, validated with `verify_release_finals.py` | `specs/{tsg}/{WG}/{spec}/Rel-NN/*.zip` |
| 4 Emails | `src/scripts/emails/` (01, 02, 03, 06, 07, 08, 09 in order) | `emails/{tsg}/{WG}/{archives.jsonl, messages/, attachments/}` |
| Extract on demand | `src/scripts/extract/` | Regenerate `data/data_extracted/{cat}/{tsg}/{WG}/...` when needed rather than keeping it permanently |

- Specification catalog and index: `data/data_raw/specs/{spec_master_list.csv, spec_release_index.csv}`. Keep their reference copies at the category root.
- Keep original ZIP or DOCX files, rather than extracted items, in `data/data_raw/`. Regenerate extracted files under `data/data_extracted/` as needed and remove them when finished.

---

## File management

See [cleanup guide §6b](docs/cleanup-guide.md) for details.

- Root metadata for this subtree consists of `COLLECTION_RULES.md`, `README.md`, `pyproject.toml`, `uv.lock`, and `.gitignore`.
- Put documents in `docs/`, reusable scripts in `src/scripts/{cat}/`, and one-off files under `/tmp/`. Use `logs/{cat}/{tsg}/{WG}/` for WG logs, `logs/{cat}/` for cross-WG or pipeline logs, and `logs/audit/` for cross-cutting audits. Keep the reference catalog in `data/data_raw/{cat}/`. Store compressed catalog snapshots and backups in `logs/{cat}/`.
- Use uppercase only for the two root Markdown names and proper 3GPP identifiers such as `RAN1` and `TSGR4_118`. Use lowercase kebab case for docs and lowercase snake case for scripts and logs. Snapshot or audit names use `{task}_{scope}_{YYYYMMDD_HHMMSS}.{log|json|jsonl|txt|csv}[.gz]`. A replaceable status file in a WG directory may use a fixed filename with an extension. Keep versions in the changelog instead of filename suffixes such as `_v1`, `_final`, or `_old`. A last-updated heading is reserved for the current status snapshot.
- Pipeline steps use `NN[b]_verb_phrase[_tsg].py`, with a sequence number unique within the category, optional `b` for supplements, and singular TSG suffix such as `_ran`. Use `verb_object.py` for operational tools, `run_*` for orchestrators, and `*common.py` for shared modules. `verify_workspace_conventions.py` checks these conventions during scheduled review.
- Record status in `docs/data-status-report.md`, changes in `docs/changelog.md`, and session context outside the repository. Avoid separate handoff files such as SESSION_HANDOFF. Create new Markdown or Python files when requested or reusable; otherwise edit the existing material or use `/tmp/`.

---

## Operational references

- [Routine checks, cleanup, validation tools, and false-positive patterns](docs/cleanup-guide.md)
- [Current collection scope verification](docs/cleanup-guide.md)
- [Documentation index](docs/README.md)
