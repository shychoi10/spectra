# Step 1. Build the RAN2 ontology

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-1/step1_ontology.md)

## Overview

Design the knowledge graph ontology and generate instances from 3GPP RAN2 TDoc metadata in Excel.

## Stages

| Stage | Task | Output | Status |
|-------|------|--------|--------|
| 1-1. Ontology design | Follow the seven Ontology 101 steps | 1,807-line specification | Complete |
| 1-2. Review the specification | Check all 22 items | Nine corrections | Complete |
| 1-3. Generate instances (ABox) | Run scripts 01 through 04 | Nine `*.jsonld` files | Complete |
| 1-4. Check implementation against the specification | Compare implementation output with the design | Required checks pass and one enum warning is reported | Complete |

---

## Stage 1-1. Ontology design

**Specification.** [RAN2 TDoc List ontology](design-spec/tdoc_ontology_specs(Tdoc_list).md).

### Ontology 101 results

| Step | Task | Result |
|------|------|--------|
| Step 1 | Define domain, scope, and competency questions (CQs) | 25 CQs |
| Step 2 | Reuse existing ontologies | References to DC and FOAF |
| Step 3 | List key terms | 11 classes, 15 object properties (OP), and 35 data properties (DP) |
| Step 4 | Define classes and their hierarchy | 11 classes |
| Step 5 | Define properties | 50 properties (15 OP, 35 DP) |
| Step 6 | Define constraints | Cardinality and enums |
| Step 7 | Specify instance generation | Pipeline design |

### Class structure

```
Tdoc
├── CR (Change Request)
└── LS (Liaison Statement)

Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup
```

---

## Stage 1-2. Review the specification (22 checks)

Before implementing Phase 1, the team checked the specification against the available source data.

### Validation areas

| Area | Checks | Result |
|------|--------|--------|
| H (horizontal comparison) | 4 | Pass with one warning |
| V (consistency among steps) | 7 | All passed |
| D (data checks) | 9 | Passed after correcting two failures |
| X (cross-checks) | 2 | Passed |

### Nine corrections

The numbers in parentheses reflect a later recount of the JSON-LD instances.

| # | Correction |
|---|------------|
| 1 | Removed numeric codes 1, 2, and 3 from `crCategory`. None occurred in the checked data. Active values are A–F |
| 2 | Corrected `crRevision` counts to 11,781, or 32.8% of 35,953 CRs |
| 3 | Updated the TDoc count after deduplication to 124,271 |
| 4 | Changed `modifies` cardinality from `1` to `0..*`. A preliminary CR can have no Spec, and other CRs can list multiple specifications |
| 5 | Changed `revisedTo` from `0..1` to `0..*` (242 multi-value cases) |
| 6 | Changed `replyTo` from `0..1` to `0..*` (197 multi-value cases) |
| 7 | Updated the summary of functional properties, which have a single value |
| 8 | Removed the release column contamination estimate after a 0% measurement |
| 9 | Updated counts to account for duplicated TDoc Lists |

---

## Stage 1-3. Generate instances

### Pipeline

| Stage | Script | Output |
|-------|--------|--------|
| A | `01_company_normalization.py` | `RAN2/company_aliases_significant.json` (279 entries) |
| B | `02_reference_classes.py` | JSON-LD for eight reference classes |
| C | `03_tdoc_instances.py` | Tdoc, CR, and LS JSON-LD |
| D | `04_validation.py` | Validation report |

All stages use deterministic rules and run without calling a language model.

### Normalize company names (Stage A)

- Preserve commas inside parentheses while removing role markers, including parenthesized labels and role suffixes.
- Extract unique company names.
- Normalize names from built-in aliases and the RAN2 input. The normalizer also uses RAN1 `company_aliases_significant.json` when present as a secondary dictionary for case and spelling variants. RAN2 builds can run independently.
- `--min-company-tdocs` sets the minimum contribution count after alias grouping, with a default of 10. The recorded count of 279 companies used that default.

### Implementation details

- **Multiple revisedTo, replyTo, and replyIn references.** When a cell contains only TDoc numbers and separators such as commas, slashes, parentheses, or equals signs, store one list entry per number. When the cell also contains text such as a document title, keep the whole cell as one reference.
- **Column normalization.** Apply five mappings in `.xlsm` files, including `TDoc #` to `TDoc`.
- **Deduplicate by tdocNumber.** When two lists cover the same meeting (#93-BIS, #95-BIS, or #131bis), merge the 3,524 overlapping rows by column into the earlier row. The recorded run went from 127,795 input rows to 124,271 unique records. `duplicate_input_merge.txt` records filled columns and conflicts where the first value was kept.
- **Bis naming.** Normalize BIS, Bis, and bis to lowercase `bis`.
- **Release format.** Accept values prefixed by `Rel-`.

### Output files

| File | Instances | Size (MiB) |
|------|-----------|------------|
| tdocs.jsonld | 124,271 | 90.7 |
| agenda_items.jsonld | 9,192 | 1.9 |
| contacts.jsonld | 1,817 | 0.3 |
| work_items.jsonld | 779 | 0.1 |
| companies.jsonld | 279 | 0.1 |
| working_groups.jsonld | 142 | 0.0 |
| specs.jsonld | 85 | 0.0 |
| meetings.jsonld | 61 | 0.0 |
| releases.jsonld | 15 | 0.0 |
| **Total** | **136,641** | **About 93.2 MiB** |

The nine files total about 93.2 MiB. The output directory also holds the processing records `duplicate_input_merge.txt` and `skipped_non_tdoc_files.txt`. Neo4j counts are higher because Phases 2 through 11 write to the same graph. See [Step 2](step2_database.md).

### Map specification titles

Use the central mapping to set `specTitle` on Spec instances.

**Input.** `ontology/input/spec_titles.json`.

| Item | Description |
|------|-------------|
| Lookup | Resolve `specNumber` to `specTitle` |
| Source | Covers of local 3GPP archive documents. The path, SHA, edition, and release for each entry are in `ontology/input/spec_titles.provenance.json` |
| Entries | 69 specifications shared by RAN1 through RAN5. Reasons for excluding 12 whose originals are missing locally appear in the provenance file's `excluded` list |
| Key format | Use normalized numbers with three decimal digits, such as `38.300`. No abbreviations or alias keys |

#### Restore trailing zeros in specification numbers

When a TDoc List Spec cell is numeric, pandas reads it as a float and drops trailing zeros. For example, 38.300 becomes 38.3 and 38.340 becomes 38.34. `normalize_spec_number` in `02_reference_classes.py` restores the third decimal place, normalizes `TS` and `TR` prefixes and `NN NNN` spacing, and rejects values without a specification number format.

### Script layout

```
ontology/
├── input/tsg/RAN/formal/meetings/RAN2/TDoc_List/  # 64 TDoc List spreadsheets
├── intermediate/tsg/RAN/formal/
│   ├── RAN2/phase-1/company_raw.json              # Regular-expression extraction output
│   └── RAN2/phase-1/company_aliases.json          # Rule-based alias normalization output
└── output/tsg/RAN/formal/instances/phase-1/RAN2/  # JSON-LD output

scripts/tsg/RAN/formal/RAN2/phase-1/jsonld/
├── 01_company_normalization.py
├── 02_reference_classes.py
├── 03_tdoc_instances.py
├── 04_validation.py
├── meeting_id.py           # Read the meeting ID from the filename (02 and 03)
├── submitter_roles.py      # Remove role markers from the Source cell (01 and 03)
└── tdoc_list_binding.py    # Check that values align with their column headers
```

---

## Inputs and outputs

**Input.** `ontology/input/tsg/RAN/formal/meetings/RAN2/TDoc_List/*.xlsx` and `*.xlsm`, covering 64 files and 61 historical meetings.

**Outputs**

- **TBox (schema).** `ontology/schema/tdoc-ontology.ttl`, shared with RAN1.
- **ABox (instances).** `ontology/output/tsg/RAN/formal/instances/phase-1/RAN2/*.jsonld`, totaling 136,641 recorded instances across nine files.

---

## Stage 1-4. Verify against the specification

| Validation | Recorded result |
|------------|-----------------|
| Tdoc classification (78,518 Tdocs, 35,953 CRs, and 9,800 LSs) | Matched the specification |
| Required properties with null values | 0 |
| Enums | One `releaseName` value of `Rel-21`. It is a known warning in `KNOWN_WARN_AXES` in `04_validation.py`, so this run exited with 0 |
| Internal references | Passed. External references can remain unmatched |

---

## Related documents

- [Phase 1 overview](README.md)
- [Step 2. Build the database](step2_database.md)
- [TDoc ontology specification](design-spec/tdoc_ontology_specs(Tdoc_list).md)
