# Naming Conventions

**English** · [한국어](../../../common/standards/naming_conventions.md)

**Applies to** new names in the ontology, code, and documentation, and to reviews of
existing names.

The class, property, and ID tables give representative examples. For a complete
list or the exact keys for a phase, consult the current schema and the design and
loader for the applicable working group (WG) and phase.

---

## Overview

This document defines naming conventions for the SPECTRA ontology, code, and
documentation.

---

## 1. Ontology naming

### 1.1 Classes

| Rule | PascalCase |
|------|------------|
| Form | Capitalize the first letter of each word and join the words |
| Examples | `Tdoc`, `Meeting`, `Company`, `TechnicalReport` |

**Classes by phase**

| Phase | Classes |
|-------|--------|
| Phase-1 | `Tdoc`, `Meeting`, `Company`, `Contact`, `AgendaItem`, `WorkItem`, `Release`, `Spec` |
| Phase-2 | `Agreement`, `Conclusion`, `WorkingAssumption`, `Summary`, `SessionNotes`, `Figure`, `Table`, `Chart` |
| Phase-3 | `Section`, `TSTable`, `TSFigure` |
| Phase-4 | `CRPack` |
| Phase-5 | `TechnicalReport`, `TRImpact` |
| Phase-6–9 | These phases store chunks as Qdrant points rather than ontology classes, in the `{wg}_tdoc_chunks`, `{wg}_ts_sections`, `{wg}_cr_chunks`, and `{wg}_tr_sections` collections |

---

### 1.2 Properties

| Rule | camelCase |
|------|-----------|
| Form | Start with a lowercase letter and capitalize the first letter of each subsequent word |
| Examples | `tdocNumber`, `meetingNumber`, `specTitle`, `sectionId` |

**Common properties**

| Class | Property | Description |
|--------|------|------|
| Tdoc | `tdocNumber` | TDoc identifier (R1-XXXXXXX) |
| Tdoc | `title` | TDoc title |
| Tdoc | `type` | Type (CR, LS, discussion, etc.) |
| Tdoc | `status` | Outcome (approved, agreed, noted, etc.) |
| Meeting | `meetingNumber` | Meeting number (RAN1#XXX) |
| Meeting | `canonicalMeetingNumber` | Normalized meeting number |
| Company | `companyName` | Company name |
| Spec | `specNumber` | Specification number (38.XXX) |
| Spec | `specTitle` | Specification title |
| Section | `sectionId` | Phase-3 release-specific section ID (`38.214-Rel-15-5.2.1`) |
| Section | `sectionNumber` | Section number (X.X.X) |
| Section | `sectionTitle` | Section title |
| Resolution | `resolutionId` | Resolution ID (AGR-XXX-X-XXX) |
| Resolution | `content` | Resolution text |
| CR | `reasonForChange` | Reason for change |
| CR | `summaryOfChange` | Summary of change |
| TechnicalReport | `trNumber` | TR number (38.XXX) |
| TechnicalReport | `scope` | Study scope |
| TechnicalReport | `conclusions` | Study conclusions |

---

### 1.3 Relationships

| Rule | UPPER_SNAKE_CASE |
|------|------------------|
| Form | Use uppercase letters and join the words with underscores |
| Examples | `SUBMITTED_BY`, `PRESENTED_AT`, `MODIFIES` |

**Relationships by phase**

| Phase | Relationship | Direction |
|-------|------|------|
| Phase-1 | `SUBMITTED_BY` | Tdoc → Company |
| Phase-1 | `PRESENTED_AT` | Tdoc → Meeting |
| Phase-1 | `RELATED_TO` | Tdoc → WorkItem |
| Phase-1 | `HAS_AGENDA` | Meeting → AgendaItem |
| Phase-1 | `SENT_TO` | Tdoc (LS) → WorkingGroup |
| Phase-2 | `MADE_AT` | Resolution → Meeting |
| Phase-2 | `REFERENCES` | Resolution → Tdoc |
| Phase-2 | `HAS_SUMMARY` | Meeting → Summary |
| Phase-2 | `HAS_SESSION_NOTES` | Meeting → SessionNotes |
| Phase-2 | `HAS_FIGURE` | Resolution → Figure |
| Phase-3 | `HAS_SECTION` | Spec → Section |
| Phase-3 | `PARENT_OF` | Section → Section |
| Phase-3 | `REFERENCES_SECTION` | Section → Section |
| Phase-3 | `HAS_TABLE` | Section → TSTable |
| Phase-3 | `HAS_FIGURE` | Section → TSFigure |
| Phase-4 | `MODIFIES` | CR → Spec |
| Phase-4 | `MODIFIES_SECTION` | CR → Section |
| Phase-4 | `HAS_CR` | CRPack → CR |
| Phase-4 | `AFFECTS_CORE_SPEC` | CR → Spec (core spec) |
| Phase-4 | `AFFECTS_TEST_SPEC` | CR → Spec (test spec) |
| Phase-4 | `AFFECTS_OM_SPEC` | CR → Spec (O&M spec) |
| Phase-5 | `DOCUMENTS` | TechnicalReport → Spec |
| Phase-5 | `HAS_TR_IMPACT` | TechnicalReport → TRImpact |
| Phase-5 | `IMPACTS_SPEC` | TRImpact → Spec |
| Phase-5 | `IMPACTS_SECTION` | TRImpact → Section |

---

## 2. Identifier formats

### 2.1 Entity IDs

| Entity | Form | Example |
|--------|------|------|
| Tdoc | `R1-XXXXXXX` | `R1-2504855` |
| Meeting | `RAN1#XXX` | `RAN1#121` |
| Spec | `38.XXX` | `38.214` |
| Section | `{spec}-Rel-{release}-{number}` | `38.214-Rel-15-5.2.1` |
| Resolution | `AGR-{meeting}-{agenda}-{seq}` | `AGR-121-7-002` |
| TR | `38.XXX` | `38.843` |

In Phase-1, `Spec` is the specification hub identified by `specNumber`. In Phase-3,
each release-specific `Spec` uses the composite key `(specNumber, specRelease)`,
and `Section.sectionId` also contains the release.

### 2.2 Composite IDs

| Type | Form | Example |
|------|------|------|
| CRPack | `CRPACK-{meeting}-{agenda}` | `CRPACK-121-7.1` |
| TRImpact | `{tr}-impact-{spec}` | `38.843-impact-38.214` |
| TSTable | `{spec}-table-{number}` | `38.214-table-5.2.1-1` |
| TSFigure | `{spec}-figure-{number}` | `38.211-figure-6.3.1-1` |

---

## 3. File naming

### 3.1 Scripts

| Type | Form | Example |
|------|------|------|
| Ordered execution | `NN_action_target.py` | `01_parse_tr_docs.py` |
| Utility | `action_target.py` | `validate_cache_sync.py` |
| Shared module | `target_operation.py` with an agent noun for the operation | `docx_reader.py` |

### 3.2 Data files

| Type | Form | Example |
|------|------|------|
| JSON-LD | `class_name_in_plural.jsonld` | `technical_reports.jsonld` |
| Test data | `cq_test_dataset.json` | — |
| Cache | `cq_cypher_results.json` | — |
| Report | `cq_validation_report.md` | — |

### 3.3 Documents

| Type | Form | Example |
|------|------|------|
| Step guide | `stepN_task_name.md` | `step1_ontology.md` |
| Design specification | `tdoc_ontology_specs(subject).md` | `tdoc_ontology_specs(CR).md` |
| Plan | `task_improvement_plan.md` | `llm_answer_quality_improvement_plan.md` |

---

## 4. Python naming

### 4.1 Variables

| Rule | snake_case |
|------|------------|
| Form | Use lowercase letters and join the words with underscores |
| Examples | `tdoc_number`, `meeting_list`, `query_result` |

### 4.2 Functions

| Rule | snake_case with a verb followed by its object |
|------|------------------------|
| Form | Start with a verb and name its object |
| Examples | `get_tdoc_source_info()`, `validate_workflow_data()` |

### 4.3 Constants

| Rule | UPPER_SNAKE_CASE |
|------|------------------|
| Form | Use uppercase letters and join the words with underscores |
| Examples | `NEO4J_URI`, `PROJECT_ROOT`, `MAX_RETRIES` |

### 4.4 Classes

| Rule | PascalCase |
|------|------------|
| Form | Capitalize the first letter of each word and join the words |
| Examples | `WorkflowDataValidator`, `SourceExtractor` |

---

## 5. Abbreviations

### 5.1 Standard abbreviations

| Abbreviation | Full form | Use |
|------|----------|--------|
| CQ | Competency Question | Validation question |
| KG | Knowledge Graph | Knowledge graph |
| TR | Technical Report | Technical report |
| TS | Technical Specification | Technical specification |
| CR | Change Request | Change request |
| LS | Liaison Statement | Liaison statement |
| WI | Work Item | Work item |
| AGR | Agreement | Agreement |
| CON | Conclusion | Conclusion |
| WA | Working Assumption | Working assumption |

### 5.2 Capitalization of abbreviations

| Position | Rule | Example |
|------|------|------|
| At the start of a class name | Keep uppercase | `CRPack`, `TSTable` |
| At the start of a property name | Use lowercase | `crNumber`, `tsVersion` |
| In the middle of a property name | Start the component with a capital | `reasonForChange` |
| In a relationship name | Use uppercase throughout | `IMPACTS_TS` |

---

## 6. Consistency checks

### 6.1 Checklist

| Item | Check |
|------|----------|
| Class name | PascalCase |
| Property name | camelCase |
| Relationship name | UPPER_SNAKE_CASE |
| ID form | Match the regular expression for the identifier |
| File name | Follow the naming conventions |

### 6.2 Quickly find names in Turtle files

These commands find candidates when a declaration is on a single line. Zero
matches do not establish that multiline declarations or the entire schema follow
the naming rules.

```bash
# Find candidate naming violations in Turtle files.
rg "^[a-z]+:[a-z][A-Za-z0-9_]* a owl:Class" ontology/schema --glob '*.ttl'  # Class name starts lowercase.
rg "^[a-z]+:[A-Z][A-Za-z0-9_]* a owl:(Datatype|Object)Property" ontology/schema --glob '*.ttl'  # Property name starts uppercase.
```

---

## 7. File name conventions

### 7.1 Principles

| Principle | Description |
|------|------|
| **Track changes with Git** | Leave update dates and version suffixes out of ordinary document names. For records that need a dated measurement or a version identity, follow the [versioning standard](versioning_standard.md) and the exceptions below |
| **Omit `_FINAL` suffixes** | Use the current tracked file as the latest version. Avoid redundant names such as `_FINAL_FINAL` |
| **Use lowercase snake_case** | Use `spec_writing_process.md` instead of `RAN1_SPEC_UPDATE.md`, subject to the exceptions for WG names and abbreviations |
| **Prefer Git history to archive directories** | Use active names such as `pending-tasks/` for active material and `<topic>-trace/` for a research trace |

### 7.2 Permitted exceptions

| Exception | Form | Reason |
|---|---|---|
| **Release notes** | `vX.Y.Z.md` (semver) | Identifies an external release |
| **Dated lessons** | `lessons_YYYY-MM-DD.md` | Retains the date of writing in addition to the frontmatter |
| **Uppercase WG names and abbreviations** | `RAN1`, `CR`, `TS` | Preserves official standard abbreviations |
| **Identity-named directories** | Literal case or team ID such as `CP_modem_team/` or `LTM_probe/` | The name itself is an identifier. Renaming the directory can break case IDs, anonymous-label mappings, and gate keys. The declaration is `KINDS_BY_PATH` in `scripts/common/common/axis.py`, which lists permitted names for case paths |
| **Parenthesized scope suffix** | `<family>(<subject>).md`, as in `tdoc_ontology_specs(CR).md` and `email_ontology_specs(Email_thread).md` | Sibling documents in a family use the scope in parentheses as a qualifier. Standard abbreviations in that scope follow the uppercase exception in §5.1. Neither §7.1 nor §7.3 prohibits parentheses, so these names are outside the lowercase violation count |
| **Run and baseline records** | `baseline_snapshot_*`, run identifiers, and pending records follow the location and retention rules in §2 and §4 of the [record-keeping standard](record_keeping_standard.md) | Distinguishes the inputs and individual runs in the records |

### 7.3 Prohibited patterns from prior reviews

| Observed pattern | Problem | Preferred approach |
|---|---|---|
| `V8_FINAL_2026-04-27.md` | Combines a version, a final marker, and a date | Use a directory for the version, such as `validation/v8/` |
| `FINAL_FINAL_2026-04-25.md` | Repeats the final marker | Use one name for the purpose of the file and track its changes with Git |
| `audit_ran1_v3final_*.md` | Combines a version and final markers | Use one identifier when recording the result |
| `_archive_v1_to_v4/v5_v6_outdated/` | Uses nested archive directories and an `_archive_` prefix | Use Git history. Retain actual source evidence, initial failures, and unique measurements under their retention requirements. Remove duplicate supporting material once current consumers have a complete replacement |
| `RAN1_SPEC_UPDATE.md` versus `ran3_ts_expansion.md` | Inconsistent capitalization in one directory | Use lowercase, with the uppercase exception for the RAN1 abbreviation |

The table records historical examples. When checking the current repository, start
by defining the set of tracked files at the time of the check and the applicable
patterns, such as `_FINAL`, multiple version markers, `_YYYYMMDD_HHMM`, or an
`_archive_` prefix. Apply the exceptions in §7.2. Record what was checked and what
the check found. For patterns beyond the table, first establish which rule applies.

### 7.4 Applying the conventions

- **New files** follow these conventions.
- **Existing files** require a reference check before renaming, across code,
  documentation, and working memory. Update those references together. Follow
  the relevant retention contract for evidence records.
- **Existing historical names inside an archive** stay in place to preserve history.

### 7.5 Directory naming

**Established conventions**

- **General directories use kebab-case**, such as `feature-planning/`,
  `cq-workflow/`, `cq-data-quality/`, `data-integrity/`, `orphan-recovery/`,
  `domain-vocab/`, `improvement-plans/`, and `known-limitations/`.
- **Python packages use snake_case**, such as `llm_quality/`, `common/`, and
  `ontology_verification/`. This exception applies to directories with
  `__init__.py` or import dependencies.
- **3GPP and standard abbreviations stay uppercase**, such as `RAN1~5/`, `TR/`,
  `TS/`, and `CR/`.
- **Identity names use the exact declared identifier**, such as `CP_SW_team/`,
  `CP_modem_team/`, `sr_standards_board/`, and `LTM_probe/`. The allowed case
  names in `axis.py`'s `KINDS_BY_PATH` are exempt from kebab-case. Renaming them
  would change the identifiers referenced by case IDs, gate keys, and anonymous
  label mappings.

**Verification** uses check 4 in `scripts/common/data-integrity/check_directory_policy.py`.
This standard defines the scope and exceptions rather than the checker.

- **Scope** covers directories at every depth under `docs/`, `scripts/`, and
  `logs/common/`. The runner generates paths under `logs/tsg`,
  `logs/capability`, and `logs/publication` by meeting, epoch, or shard, such as
  `20260908_RAN4_86bis` and LibreOffice's `uno_packages`. Those directories are
  outside this naming convention. Extend the scope if manually named paths are
  added there.
- **Exceptions come from the declarations** in `axis.ALL_PARTITIONS`,
  `axis.TSG_REGISTRY[*]["ftp_root"]`,
  `axis.WG_REGISTRY[*]["meeting_folder_prefixes"]`, and the case paths in
  `axis.KINDS_BY_PATH`. The 3GPP abbreviations and directories containing
  `.py` files, which the checker treats as paths used for imports, also follow
  the established exceptions above. Document any new exception here first.
  A count without a defined scope and rules does not represent an exhaustive
  check (§7.3).
- **Remaining paths** are recorded individually, rather than as a count, in
  `docs/common/baselines/directory_naming_baseline.json`. A missing baseline
  returns **FAIL**. Run `--freeze` only as a manual action (§5.2 and
  `docs/common/baselines/README.md`).

**Archive policy** uses Git history in place of new directories prefixed
with `_archive/`. Keep active work under meaningful names such as
`pending-tasks/` or `<topic>-trace/`.

**When renaming**, update the README, all cross-links, script paths, and
working memory in the same change. Rerun the active tools to verify the new
paths.
