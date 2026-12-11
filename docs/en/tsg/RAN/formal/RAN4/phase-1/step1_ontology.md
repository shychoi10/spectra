# Step 1: Build the Ontology

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-1/step1_ontology.md)

## Overview

Build JSON-LD instances of TDoc, CR, and LS metadata and reference classes such as Meeting and Company from 65 RAN4 TDoc List spreadsheets (55 XLSX and 10 XLSM across 61 meetings). See “Input Data” in the [README](README.md) for which files are skipped and which lists are merged.

## Stages

| Stage | Script | Output |
|-------|--------|--------|
| A | `01_company_normalization.py` | `company_raw.json`, `company_aliases.json`, and `company_aliases_significant.json` (301 Company instances) |
| B | `02_reference_classes.py` | JSON-LD for eight reference classes (23,823 instances) |
| C | `03_tdoc_instances.py` | TDoc, CR, and LS JSON-LD (174,739 instances) |
| D | `04_validation.py` | Validation report at `logs/tsg/RAN/formal/RAN4/phase-1/VALIDATION_REPORT.md` |

Every stage uses rules and runs without an LLM. The counts below come from the recorded output files. The cumulative Neo4j counts also include data loaded by Phases 2–11. See [Step 2](step2_database.md).

## Normalize Companies (Stage A)

- Remove role markers in the Source column (parentheses and role suffixes), then split it into distinct company names using `submitter_roles.py`.
- Group names using the built-in `KNOWN_ALIASES` dictionary and the RAN1 `company_aliases_significant.json`.
- The Source column yielded 1,218 unique names (the `by_frequency` entry in `company_raw.json`). Alias grouping produced 882 representative names in `company_aliases.json`.
- Use `--min-company-tdocs` to set the minimum contribution count after combining aliases (default: 10, smoke test: 1). The recorded baseline included 301 Company instances using the default threshold (`company_aliases_significant.json`).
- The baseline JSON-LD had 39,284 TDocs (22.5%) with two or more companies in `submittedBy`.

## Reference Classes (Stage B)

| Class | Instances |
|-------|-----------|
| Meeting | 61 |
| Release | 14 |
| Company | 301 |
| Contact | 887 |
| WorkItem | 1,284 |
| AgendaItem | 20,680 |
| Spec | 334 |
| WorkingGroup | 262 |
| **Total** | **23,823** |

- Deduplicate AgendaItem instances using a key that combines the meeting and agenda number.
- Normalize Spec numbers in spreadsheet cells that lost trailing zeros (38.3 becomes 38.300) and remove `TS` and `TR` prefixes. Discard values that do not match the specification-number format.

## TDoc Instances (Stage C)

| Class | Instances |
|-------|-----------|
| Tdoc (direct) | 92,031 |
| CR (CR 36,625 + draftCR 25,191 + pCR 15,585) | 77,401 |
| LS (LS out 3,760 + LS in 1,547) | 5,307 |
| **Total** | **174,739** |

When two lists exist for the same meeting, as for #114bis, #115, and #117, merge the later-read list by column into the earlier one. Use the same merge when a TDoc appears on more than one row in a file. No `tdocNumber` was shared across meetings. See `duplicate_input_merge.txt` for the merges and `skipped_non_tdoc_files.txt` for skipped files in the output directory.

## Validation (Stage D)

| Check | Result |
|-------|--------|
| Per-class and total counts | PASS (Tdoc 92,031, CR 77,401, LS 5,307) |
| Required properties | WARN — 26 missing status or reservation-date fields across 13 rows titled `Void` in #82bis. The check excludes 2,304 TDocs without `hasContact`. |
| Internal references | WARN — one `revisedTo` points to a missing target. |
| Enum values | WARN — 5 `type` values across 1,399 records, 6 `status` values across 41 records, 6 `For` values across 614 records, and 1 `releaseName` value in 1 record. |

The three WARN categories are declared in `KNOWN_WARN_AXES` in `04_validation.py`, so the script exits with code 0. See “Known Limitations” in the [README](README.md) for counts, value lists, and checks that differ from the design specification.

## JSON-LD Output Files

| File | Instances | Size |
|------|-----------|------|
| tdocs.jsonld | 174,739 | 131.5 MiB |
| agenda_items.jsonld | 20,680 | 4.6 MiB |
| contacts.jsonld | 887 | 0.2 MiB |
| work_items.jsonld | 1,284 | 0.2 MiB |
| companies.jsonld | 301 | 0.1 MiB |
| working_groups.jsonld | 262 | 0.0 MiB |
| specs.jsonld | 334 | 0.0 MiB |
| meetings.jsonld | 61 | 0.0 MiB |
| releases.jsonld | 14 | 0.0 MiB |
| **Total** | **198,562** | **About 136.6 MiB** |

Sizes are in MiB. The output directory also contains `duplicate_input_merge.txt` and `skipped_non_tdoc_files.txt`.

## Run the Stages

```bash
# 1. Normalize companies
python scripts/tsg/RAN/formal/RAN4/phase-1/jsonld/01_company_normalization.py

# 2. Build reference classes
python scripts/tsg/RAN/formal/RAN4/phase-1/jsonld/02_reference_classes.py

# 3. Build TDoc instances
python scripts/tsg/RAN/formal/RAN4/phase-1/jsonld/03_tdoc_instances.py

# 4. Validate
python scripts/tsg/RAN/formal/RAN4/phase-1/jsonld/04_validation.py
```

## File Locations

```

## File locations

```

All five WGs share the ontology schema at `ontology/schema/tdoc-ontology.ttl`. See the [design specification](design-spec/tdoc_ontology_specs(Tdoc_list).md) for the model.
