# Record-Keeping Standard

**English** · [한국어](../../../common/standards/record_keeping_standard.md)

> This is the reference for where to put work records, how long to keep them,
> and when to remove them. It covers audit results, handoffs and session notes,
> root-cause analyses, review notes, one-time validation reports, snapshots,
> and evaluation comparisons.
>
> Clean up work records after the task. Retain only records that meet the
> conditions below. Use Git history to trace changes to tracked files.

## 0. Scope and related standards

This document deals only with where to store a work record you just created and
how long to keep it. Follow the other standards for their respective subjects.

| Subject | Reference | How this document uses it |
|---|---|---|
| File names, including rules and exceptions for `_FINAL`, `_vN`, and date suffixes | [Naming conventions §7](naming_conventions.md) | Reference only (§3) |
| Version labels for code, TTL, configuration, and lessons | [Versioning standard](versioning_standard.md) | Reference only |
| Directory structure, with the working group first under `RAN{N}/` | [Directory structure guide](directory_structure_guide.md) | Reference only |
| Checks required for cleanup | Sections 1.1, 6, and 7 of this standard | Apply [AGENTS.md §5.2](../../reference/AGENTS.md) |

Use this standard for storage locations, retention conditions, and validation
after cleanup. It applies to cleanup under AGENTS.md §5.2.

## 1. What counts as a work record

Work records are created during a task, but they are not its primary outputs,
such as code, data, a design specification, or an answer. Examples include:

- One-time audit and validation reports
- Handoff notes and session notes
- Root-cause analyses and defect tracking
- Review notes, comparisons, and evaluations
- Snapshots of measurements from a specific time

### 1.1 One-time scripts are work records too

A proof-of-concept, a one-time migration, or a one-time validation script stops
being a primary output after its purpose has been served. Apply question Q4
in §2. By default, remove it with `git rm` at the end of the task and retain its
history in Git. Before removal, complete three checks:

1. **Check references.** Use `check_broken_refs.py` to check whether documents or scripts still run the file or read it as an input. Move any needed material into its authoritative location and update its consumers. Remove links and example listings for files that have served their purpose.
2. **Verify the change.** Check that the script's changes are present and verified in the authoritative data, code, or documentation.
3. **Record the reason.** Explain in the commit message what the script did and why it was removed.

If the script is still valuable for rerunning a regression or reconstructing an
operational check, retain it and explain why in the directory's README. A file
without a retention reason still falls under Q4.

### 1.2 One-time scripts choose their own output location

Writing to an unspecified relative path puts output in the current directory.
Use an explicit output location so records land in the designated directory
regardless of where the script runs. Check all required arguments and
environment variables before starting.

1. Resolve output relative to the script itself, for example with `Path(__file__).resolve().parent`, or take an explicit path. Do not rely on `.`, `Path.cwd()`, or a bare file name.
2. Read the output path argument **before** changing `sys.argv`. This matters when a test harness changes `sys.argv` to invoke the module under test.
3. Do not supply a default for an environment variable that sets the output location. Stop if the variable is empty.
4. The repository root is for tracked entries and local entries declared with a reason in `ROOT_LOCAL_ENTRIES` in `check_directory_policy.py`. Check 8 enforces this rule. Use `--root-only` when you only need to check the root layout, for example after a tool runs.

## 2. Four decisions for each work record

Apply the specific retention agreement first if it covers a fixed-time input,
artifact, or failure record. If the agreement binds exact bytes and paths, it
takes priority over the in-place rewrite rules in §§3 and 5. Git history covers
tracked files. It does not preserve originals ignored by `.gitignore`.

```
A new work record
 ├─ Q1. Does an active tool recreate it automatically?
 │       Yes: logs/<tool>/ (ignored runtime output; a date can serve as a run ID).
 │
 ├─ Q2. Is it a fixed baseline or snapshot used in later regression comparisons?
 │       Yes: docs/common/baselines/baseline_snapshot_YYYY-MM-DD.md
 │
 ├─ Q3. Does it support a planned run, such as a pending group of tasks?
 │       Yes: logs/pending-tasks/<task>-YYYY-MM-DD/
 │
 └─ Q4. Other one-time work, such as an audit, handoff, review, or analysis.
         Default: remove it at the end of the task. Use Git history and the
         commit message to trace tracked material. Move it to a retained location
         only if it explicitly meets the criteria in §4.
```

Most work records fall under Q4. Remove them by default. Keeping them in
`docs/` in case someone needs them later makes the active references harder to
find.

Git tracks the documentation exceptions under `logs/` explicitly listed in
`.gitignore`. See the runtime README for locations and retention details.
`logs/README.md` is created locally and is outside the distribution.

## 3. Naming

After deciding where a file belongs, follow [Naming conventions §7](naming_conventions.md).
Two rules commonly apply here:

1. **Revise the same artifact in the same file.** Avoid duplicate files named with `_FINAL`, `_FINAL_FINAL`, `_vN`, or `_YYYY-MM-DD` (§§7.1 and 7.3). The current file is the authoritative version.
2. **Use date suffixes only for the §7.2 exceptions.** Those exceptions are baseline snapshots, lessons, pending-task groups, and `<task>_YYYYMMDD/` run groups. Use Git history to distinguish revisions of other work records.

## 4. When to retain a one-time record

Retain a Q4 record only when it explicitly meets one of the criteria below.
State the reason in the commit message or in the README at the destination.

| Ongoing value | Location | Format |
|---|---|---|
| Authoritative baseline cited in regression comparisons | `docs/common/baselines/` | `baseline_snapshot_YYYY-MM-DD.md` |
| Lasting rationale for a policy or decision | The applicable `<area>/` directory under `docs/common/`, `docs/tsg/build/`, or `docs/capability/answer/` | One file, named according to §7 |
| An improvement cycle | `docs/capability/answer/flywheel/cycles/cycle-NN-<topic>-YYYY-MM-DD/` | Follow the flywheel convention |
| History only, with no active citation | No retained location | Preserve tracked history in Git and remove the active copy |

When the reason is unclear, keep the work record temporary. Retain it only when
the table gives it a clear purpose and location.

## 5. Lifecycle

- **Temporary by default.** Remove Q4 records at the end of the task or put them in ignored `logs/` from the start. Do not create new files for them in `docs/`.
- **One file per check.** Overwrite the same audit or report when rerunning it. Do not create separate `v2`, rerun, or `final` files.
- **One retained record per subject.** Add to or update the same retained file. Exceptions are the fixed-time cycle records and baseline snapshots listed in §4.

## 6. Validate cleanup

Compare the current files with the retention criteria in §§2 and 4. If a
necessary rule, measurement, or piece of evidence appears only in the work
record, first transfer it to the authoritative location. Update the references
used by documents and tools before removing the file. Check any retention
agreement tied to an exact original, path, or hash first, as described in §2.

Remove exemptions that applied only to the removed file. Verify the live
files and their current check results after cleanup. Use current results as
the status, rather than accumulating old totals or removal logs.

## 7. Enforcement

- [audit_filename_versioning.py](../../../../scripts/common/data-integrity/audit_filename_versioning.py) checks for a trailing `_vN` in Python filenames under `scripts/`. It checks the path, size, and SHA-256 of registered retention exceptions.
- Check 3 in [check_directory_policy.py](../../../../scripts/common/data-integrity/check_directory_policy.py) checks filename endings such as `_vN`, `_FINAL`, `_old`, `_bak`, `.bak`, and `~`. It distinguishes legitimate names from registered exceptions. It also reports byte checks and operational-role checks separately. Use the corresponding check to verify file naming versus content or runtime behavior.
- Check 8 in that tool checks for unregistered entries in the repository root, as described in §1.2. Use `--root-only` to run it separately. Read the result for check 8 to distinguish it from other checks.
- Both tools are included in the [combined validation runner](../../../../scripts/common/data-integrity/run_all_integrity_checks.py). After cleanup, run the combined checks and compare with the existing baseline. Base the current decision on the actual files and check results.
