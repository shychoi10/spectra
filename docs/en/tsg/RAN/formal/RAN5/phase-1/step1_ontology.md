# Step 1: Build the Ontology

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-1/step1_ontology.md)

## Overview

Build JSON-LD instances of TDoc, CR, and LS metadata and reference classes such as Meeting and Company from the RAN5 TDoc List. The input (38 spreadsheets across 37 meetings) and output counts below reflect the spreadsheet-only baseline before applying the source supplements. For the seven current supplements and instructions to regenerate and verify identities, see [Source Supplements and Identity Checks](README.md#source-supplements-and-identity-validation). See “Input Data” in the [README](README.md) for how lists with different columns are read and which lists are merged.

## Stages

| Stage | Script | Output |
|-------|--------|--------|
| A | `01_company_normalization.py` | `company_raw.json`, `company_aliases.json`, and `company_aliases_significant.json` (188 Company instances) |
| B | `02_reference_classes.py` | JSON-LD for eight reference classes (10,447 instances) |
| C | `03_tdoc_instances.py` | TDoc, CR, and LS JSON-LD (65,375 instances) |
| D | `04_validation.py` | Validation report at `logs/tsg/RAN/formal/RAN5/phase-1/VALIDATION_REPORT.md` |

Every stage uses rules and runs without an LLM. The counts below come from the historical baseline output files. The cumulative Neo4j counts also include data loaded by Phases 2–11. See [Step 2](step2_database.md).

## Normalize Companies (Stage A)

- Remove role markers in the Source column (parentheses and role suffixes), then split it into distinct company names using `submitter_roles.py`.
- Group names using the built-in `KNOWN_ALIASES` dictionary, the existing RAN1 `company_aliases_significant.json` lookup, and then case-insensitive matching. If the RAN1 lookup file is unavailable, normalize with the built-in aliases and RAN5 inputs.
- The Source column yielded 600 unique names (the `by_frequency` entry in `company_raw.json`). Alias grouping produced 430 representative names in `company_aliases.json`.
- Use `--min-company-tdocs` to set the minimum contribution count after combining aliases (default: 10, smoke test: 1). The earlier baseline included 188 Company instances using the default threshold (`company_aliases_significant.json`).
- The baseline JSON-LD had 18,050 TDocs (27.6%) with two or more companies in `submittedBy`.

## Reference Classes (Stage B)

| Class | Instances |
|-------|-----------|
| Meeting | 37 |
| Release | 13 |
| Company | 188 |
| Contact | 327 |
| WorkItem | 407 |
| AgendaItem | 9,246 |
| Spec | 77 |
| WorkingGroup | 152 |
| **Total** | **10,447** |

- Deduplicate AgendaItem instances using a key that combines the meeting and agenda number.
- Normalize Spec numbers in spreadsheet cells that lost trailing zeros (38.3 becomes 38.300) and remove `TS` and `TR` prefixes. Discard values that do not match the specification-number format. If a release value shifted into the Spec cell, recover the specification number from the Version cell.
- Keep only values starting with `Rel-` from the Release column.

## TDoc Instances (Stage C)

| Class | Instances |
|-------|-----------|
| Tdoc (direct) | 8,750 |
| CR (CR 54,094 + pCR 1,959 + draftCR 34) | 56,087 |
| LS (LS in 354 + LS out 184) | 538 |
| **Total** | **65,375** |

For meeting #98, which has two lists, merge the later-read list by column into the earlier one. See `duplicate_input_merge.txt` in the output directory for the merge record. No files were skipped.

## Validation (Stage D)

| Check | Result |
|-------|--------|
| Per-class and total counts | PASS (Tdoc 8,750, CR 56,087, LS 538) |
| Required properties | PASS |
| Internal references | PASS — the report notes, for information only, 595 `submittedBy` references to infrequent companies without Company instances, 68 `originalLS` references and 12 `replyTo` references to non-3GPP documents. |
| Enum values | WARN — Release instances `Rel-20` and `Rel-21` are missing from the specification's `releaseName` list. |

The earlier validator listed the enum WARN in `KNOWN_WARN_AXES` in `04_validation.py` and exited with code 0. The current validator reads expected counts and WARN declarations for the inputs through `phase1_count_contract` and exits with code 0 when the declared WARN categories match the actual ones. Twenty-three TDocs select `Rel-20`, and one TDoc (`R5-264018`) selects `Rel-21`.

## JSON-LD Output Files

| File | Instances | Size |
|------|-----------|------|
| tdocs.jsonld | 65,375 | 56.6 MiB |
| agenda_items.jsonld | 9,246 | 1.9 MiB |
| contacts.jsonld | 327 | 0.1 MiB |
| work_items.jsonld | 407 | 0.1 MiB |
| companies.jsonld | 188 | 0.0 MiB |
| working_groups.jsonld | 152 | 0.0 MiB |
| specs.jsonld | 77 | 0.0 MiB |
| meetings.jsonld | 37 | 0.0 MiB |
| releases.jsonld | 13 | 0.0 MiB |
| **Total** | **75,822** | **About 58.8 MiB** |

Sizes are in MiB. The output directory also contains `duplicate_input_merge.txt`.

## Run the Stages

```bash
# 1. Normalize companies
python scripts/tsg/RAN/formal/RAN5/phase-1/jsonld/01_company_normalization.py

# 2. Build reference classes
python scripts/tsg/RAN/formal/RAN5/phase-1/jsonld/02_reference_classes.py

# 3. Build TDoc instances
python scripts/tsg/RAN/formal/RAN5/phase-1/jsonld/03_tdoc_instances.py

# 4. Validate
python scripts/tsg/RAN/formal/RAN5/phase-1/jsonld/04_validation.py
```

## File Locations

```

## File locations

```

All five WGs share the ontology schema at `ontology/schema/tdoc-ontology.ttl`. See the [design specification](design-spec/tdoc_ontology_specs(Tdoc_list).md) for the model.
