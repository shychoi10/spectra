# Step 1: Build the ontology

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-1/step1_ontology.md)

## Overview

Extract TDoc, CR and LS metadata and reference classes such as Meeting and Company from 63 RAN3 TDoc List spreadsheets (56 XLSX and 7 XLSM covering 60 meetings). The result is a set of JSON-LD instances.

## Stages

| Stage | Script | Output |
|-------|--------|--------|
| A | `01_company_normalization.py` | `company_raw.json`, `company_aliases.json` and `company_aliases_significant.json` (188 companies) |
| B | `02_reference_classes.py` | JSON-LD for 8 reference classes (5,827 instances) |
| C | `03_tdoc_instances.py` | TDoc, CR and LS JSON-LD (60,566 instances) |
| D | `04_validation.py` | Validation report at `logs/tsg/RAN/formal/RAN3/phase-1/VALIDATION_REPORT.md` |

All four stages use deterministic rules and make no LLM calls. The counts below come from the saved output files. Neo4j also contains records loaded by Phases 2–11 and therefore has higher counts ([step2_database.md](step2_database.md)).

## Company normalization (Stage A)

- Strip role markers (parentheses and role suffixes) from the Source column and split the remaining text into individual company names (`submitter_roles.py`).
- Group names using the embedded `KNOWN_ALIASES` dictionary and RAN1's `company_aliases_significant.json`.
- The Source column contains 935 distinct names (`by_frequency` in `company_raw.json`). Consolidating aliases leaves 730 representative names (`company_aliases.json`).
- Apply `--min-company-tdocs` after merging aliases. Its default is 10. The saved default run produced 188 companies (`company_aliases_significant.json`).
- The JSON-LD contains 16,553 TDocs (27.3%) with two or more companies in `submittedBy`.

## Reference classes (Stage B)

| Class | Instances |
|-------|----------:|
| Meeting | 60 |
| Release | 13 |
| Company | 188 |
| Contact | 425 |
| WorkItem | 570 |
| AgendaItem | 4,200 |
| Spec | 129 |
| WorkingGroup | 242 |
| **Total** | **5,827** |

- Deduplicate agenda items using a key that combines the meeting and agenda number.
- Normalize numeric cells that dropped a trailing zero (38.3 → 38.300) and remove `TS` or `TR` prefixes. Discard values that do not have a spec-number format.

## TDoc instances (Stage C)

| Class | Instances |
|-------|----------:|
| Tdoc (direct) | 31,399 |
| CR (16,937 CR + 3,802 pCR + 3,265 draftCR) | 24,004 |
| LS (3,003 LS out + 2,160 LS in) | 5,163 |
| **Total** | **60,566** |

For #121, #125bis and #129bis, the input contained two lists for the same meeting. The 2,840 overlapping rows (1,144, 864 and 832) were merged into the earlier row column by column. The output directory's `duplicate_input_merge.txt` records filled blanks, 143 cases where Status changed from `available` to a decision, and 1,174 conflicts between populated values in which the earlier value was retained. No TDoc number was shared across different meetings.

For workbooks with multiple sheets, read the sheet whose name contains both `tdoc` and `list`. For #129, that sheet's 963 records form a proper subset of `Final_All TDocs`, so read that sheet next and add its 88 unique records. For #125bis, #127-bis and #127, another sheet contains 5, 11 and 1 TDocs not on the selected sheet, respectively. Neither sheet contains the other in full, so the additional sheet is not read. The output directory's `skipped_non_tdoc_files.txt` records these decisions.

## Validation (Stage D)

| Check | Result |
|-------|--------|
| Instance counts by class and total | PASS (31,399 Tdoc, 24,004 CR and 5,163 LS) |
| Required properties | PASS. The 5,808 TDocs without `hasContact` are allowed under Spec §9.2, which defines cardinality 0..*. |
| Internal references | WARN. 11 `hasContact` edges and one `replyTo` edge have missing targets. |
| Enum values | WARN. Four For values across 1,417 rows and ten Status values across 88 rows. |

Both warning categories are declared in `KNOWN_WARN_AXES` in `04_validation.py`, so the process exits with code 0. See the known limitations section of [README.md](README.md) for counts and values.

## JSON-LD output files

| File | Instances | Size |
|------|----------:|-----:|
| tdocs.jsonld | 60,566 | 45.5 MB |
| agenda_items.jsonld | 4,200 | 0.9 MB |
| contacts.jsonld | 425 | 0.1 MB |
| work_items.jsonld | 570 | 0.1 MB |
| companies.jsonld | 188 | 0.0 MB |
| working_groups.jsonld | 242 | 0.0 MB |
| specs.jsonld | 129 | 0.0 MB |
| meetings.jsonld | 60 | 0.0 MB |
| releases.jsonld | 13 | 0.0 MB |
| **Total** | **66,393** | **About 46.6 MB** |

Sizes are measured in MiB. The output directory also contains `duplicate_input_merge.txt` and `skipped_non_tdoc_files.txt`.

## Run

```bash
# 1. Normalize company names
python scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/01_company_normalization.py

# 2. Generate reference classes
python scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/02_reference_classes.py

# 3. Generate TDoc instances
python scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/03_tdoc_instances.py

# 4. Validate
python scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/04_validation.py
```

## File locations

```
ontology/
├── input/tsg/RAN/formal/meetings/RAN3/TDoc_List/   # Input: 63 spreadsheets
├── intermediate/tsg/RAN/formal/RAN3/phase-1/       # Intermediate: company_raw, company_aliases, company_aliases_significant
└── output/tsg/RAN/formal/instances/phase-1/RAN3/   # Output: 9 JSON-LD files and 2 processing logs

scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/
├── 01_company_normalization.py
├── 02_reference_classes.py
├── 03_tdoc_instances.py
├── 04_validation.py
├── meeting_id.py           # Extract meeting IDs from filenames (02 and 03)
├── submitter_roles.py      # Remove role markers from Source (01 and 03)
├── date_swap.py            # Detect a day/month swap across a date column (03)
└── tdoc_list_binding.py    # Check header-to-value alignment (01, 02 and 03)
```
