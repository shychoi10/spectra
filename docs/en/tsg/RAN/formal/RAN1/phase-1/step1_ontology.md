# Step 1. Build the RAN1 ontology

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-1/step1_ontology.md)

## Overview

Design the knowledge graph ontology and generate instances from 3GPP TDoc metadata in Excel.

The completion markers and counts below describe initial design and validation and later JSON-LD generations. Check the input scope and run logs to confirm the current output.

## Stages

| Stage | Task | Output | Recorded status |
|-------|------|--------|-----------------|
| 1-1. Generate the Turtle schema (TBox) | Complete the seven Ontology 101 steps and write the schema | `tdoc-ontology.ttl` | Complete |
| 1-2. Validate against data | Compare the design specification with source data | Validation report | Complete |
| 1-3. Generate instances (ABox) | Implement the four-stage generation pipeline | Nine `*.jsonld` files | Complete |
| 1-4. Check implementation against the specification | Compare implementation output with the design | Validation report | Complete |

---

## Stage 1-1. Design the ontology and generate its Turtle schema (TBox)

**Specification.** [RAN1 TDoc List ontology](design-spec/tdoc_ontology_specs(Tdoc_list).md).

**Output.** [Turtle ontology schema](../../../../../../../ontology/schema/tdoc-ontology.ttl).

### Ontology 101 results

| Step | Task | Result |
|------|------|--------|
| Step 1 | Define domain, scope, and competency questions (CQs) | 25 CQs |
| Step 2 | Reuse existing ontologies | References to DC, FOAF, and SKOS |
| Step 3 | List key terms | 61 terms, including 11 classes, 15 object properties (OP), and 35 data properties (DP) with aliases |
| Step 4 | Define classes and their hierarchy | 11 classes, including Tdoc, CR, and LS |
| Step 5 | Define properties | 50 properties (15 OP and 35 DP including aliases) |
| Step 6 | Define constraints | Cardinality, enums, and related constraints |
| Step 7 | Specify instance generation | Four-stage pipeline design |

### Turtle schema validation results (TBox)

| Item | Result |
|------|--------|
| Syntax | Valid (rdflib) |
| Triples | 277 |
| Classes | 11 |
| Object properties | 15 |
| Data properties | 35, including aliases |
| Class hierarchy | CR and LS are `rdfs:subClassOf` Tdoc |
| Inverse relationships | `isRevisionOf` and `revisedTo`, `replyTo` and `replyIn` |

### Class structure

```
Tdoc
├── CR (Change Request)
└── LS (Liaison Statement)

Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup
```

---

## Stage 1-2. Validate against data

**Scope.** RAN1 #84 through #122b, comprising 59 meetings and 123,677 TDocs.

### Validation summary

| Item | Result | Notes |
|------|--------|-------|
| Column structure | Matched | 31 or 36 columns, with #107b-e as the boundary |
| Enum values | Updated | Added six types, five statuses, and seven releases |
| Company normalization | Required | Expected a reduction from 1,167 to about 300 |
| Data integrity | Good | Required columns contained values |

### Enum updates

| Enum | Values added |
|------|--------------|
| Type | draft TS, pCR, response, WID new, SID new, WI summary |
| Status | available (24,881 occurrences), reserved, merged, not concluded, conditionally agreed |
| Release | Rel-8 through Rel-14 (legacy) |
| CR Category | C (Functional modification), E (Early implementation) |

### What needed normalization

| Entity | Normalization needed | Reason |
|--------|----------------------|--------|
| **Company** | Yes | Case, spelling variants, role markers, and parentheses |
| WorkItem | No | Consistent codes |
| WorkingGroup | No | Standard abbreviations such as RAN1 and SA2 |
| Spec | No | Numeric format, for example 38.212 |
| Agenda | No | Numbered hierarchy, for example 9.1 and 9.1.1 |
| Contact | No | Unique Contact ID |

### Instances by class (59 meetings)

| Class | Count | Notes |
|-------|-------|-------|
| Tdoc (general) | 105,412 | discussion, other, and related types |
| CR | 10,544 | CR, draftCR, pCR |
| LS | 6,301 | LS in, LS out |
| Meeting | 59 | |
| Company | About 300 | After normalization |
| Contact | 993 | |
| WorkItem | 419 | |
| AgendaItem | 6,434 | JSON-LD deduplicates by meeting and agendaNumber |
| Release | 13 | Rel-8 through Rel-20 |
| Spec | 85 | |
| WorkingGroup | 118 | |
| **Total** | **About 125,000 or more** | |

---

## Stage 1-3. Generate instances

### Implementation

#### Pipeline

| Stage | Goal | Output | Recorded status |
|-------|------|--------|-----------------|
| A | Normalize companies | `company_aliases_significant.json` (225 entries) | Complete |
| B | Generate reference classes | JSON-LD for eight reference classes | Complete |
| C | Generate Tdoc, CR, and LS instances | 127,149 document instances | Complete |
| D | Validate output | `logs/tsg/RAN/formal/RAN1/phase-1/VALIDATION_REPORT.md` | Complete |

All stages use deterministic rules and run without calling a language model. Company normalization in `01_company_normalization.py` uses regular expressions and alias rules.

### Script layout

```
ontology/
├── input/tsg/RAN/formal/meetings/RAN1/TDoc_List/  # 62 TDoc List spreadsheets
├── intermediate/tsg/RAN/formal/RAN1/phase-1/
│   ├── company_raw.json                           # Regular-expression extraction output
│   ├── company_aliases.json                       # Rule-based alias normalization output
│   └── company_aliases_significant.json           # Filtered by --min-company-tdocs (default 10)
└── output/tsg/RAN/formal/instances/phase-1/RAN1/  # JSON-LD output

scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/            # Implementation
├── 01_company_normalization.py
├── 02_reference_classes.py
├── 03_tdoc_instances.py
├── 04_validation.py
├── meeting_id.py           # Read the meeting ID from the filename (02 and 03)
├── submitter_roles.py      # Remove role markers from the Source cell (01 and 03)
└── tdoc_list_binding.py    # Check that values align with column headers
```

### Implementation checklist

- [x] Stage A. Company normalization
  - [x] Separate role labels using regular expressions.
  - [x] Extract 962 unique company names.
  - [x] Normalize names with rules (692).
  - [x] Keep those with at least 10 contributions (225).
- [x] Stage B. Reference classes
  - [x] Meeting (62)
  - [x] Release (13)
  - [x] Company (225)
  - [x] Contact (1,048)
  - [x] WorkItem (429)
  - [x] AgendaItem (6,562)
  - [x] Spec (76)
  - [x] WorkingGroup (140)
- [x] Stage C. Tdoc, CR, and LS
  - [x] Tdoc (109,902)
  - [x] CR (10,820)
  - [x] LS (6,427)
- [x] Stage D. Validation
  - [x] Check instance counts.
  - [x] Check required properties.
  - [x] Check referential integrity.
  - [x] Check enum values.

### Recorded final counts

| Item | Count |
|------|-------|
| Instances | 135,704 |
| Total size | About 86 MiB (90,262,589 bytes, nine JSON-LD files) |
| Validation | All checks passed |

### Map specification titles

Use the central mapping to set `specTitle` on Spec instances.

**Input.** `ontology/input/spec_titles.json`.

| Item | Description |
|------|-------------|
| Lookup | Resolve `specNumber` to `specTitle` during Phase 1, 4, and 5 JSON-LD generation |
| Source | Covers of local 3GPP archive documents. The path, SHA, edition, and release for each entry are in `ontology/input/spec_titles.provenance.json` |
| Entries | 69 specifications shared by RAN1 through RAN5. Reasons for excluding 12 whose originals are missing locally appear in the provenance file's `excluded` list |
| Key format | Use normalized numbers with three decimal digits, such as `38.300`. No abbreviations or alias keys |

#### Restore trailing zeros in specification numbers

When a TDoc List Spec cell is numeric, pandas reads it as a float and can drop trailing zeros, for example turning 38.300 into 38.3. `normalize_spec_number` in `02_reference_classes.py` restores three decimal digits before the lookup, so the mapping needs no shortened keys.

### Output files

| File | Instances | Size |
|------|-----------|------|
| tdocs.jsonld | 127,149 | 84.3 MB |
| agenda_items.jsonld | 6,562 | 1.4 MB |
| contacts.jsonld | 1,048 | 0.2 MB |
| work_items.jsonld | 429 | 0.1 MB |
| companies.jsonld | 225 | 0.1 MB |
| working_groups.jsonld | 140 | 0.0 MB |
| specs.jsonld | 76 | 0.0 MB |
| meetings.jsonld | 62 | 0.0 MB |
| releases.jsonld | 13 | 0.0 MB |

> These are historical measurements of the **JSON-LD stage**, totaling 135,704 instances in nine files, as in the Phase 1 overview. That stage skips spreadsheets such as participant lists that are not TDoc Lists, deduplicates AgendaItem by meeting and `agendaNumber`, and normalizes specification numbers. The recorded `meetings.jsonld` contains 62 records and preserves `-e` variants. The current loader merges Meeting nodes on the JSON-LD `@id`, so ordinary and electronic meetings keep separate identities, while `canonicalMeetingNumber` remains a property. An older Neo4j snapshot before these corrections covered a different scope, for example 1,335 AgendaItem nodes versus 6,562 JSON-LD instances. Interpret DB totals that include Phases 2 through 11 using the specific run's scope and date.

---

## Inputs and outputs

**Input.** `ontology/input/tsg/RAN/formal/meetings/RAN1/TDoc_List/*.xlsx` (62 files in the recorded run).

**Outputs**

- **TBox (schema).** `ontology/schema/tdoc-ontology.ttl`. The Stage 1-1 counts (277 triples and 11 classes) and later counts (1,138 triples and 32 classes) are from their respective runs. Use the current schema file as the reference.
- **ABox (instances).** `ontology/output/tsg/RAN/formal/instances/phase-1/RAN1/*.jsonld` (135,704 recorded instances across nine files).

---

## Stage 1-4. Verify against the specification

### Validation summary

| Area | Recorded result |
|------|-----------------|
| Instance counts (11 classes) | All within specification ranges |
| Class hierarchy (Tdoc, CR, and LS) | Exact match |
| Type-to-class mappings (16) | All correct |
| Properties (49) | All implemented |
| Enum values (45+) | All valid |
| Namespaces (4) | Exact match |
| Four-stage pipeline | Compliant |
| Validation report format | Matched the specification |

### Recorded differences

| Item | Design | Observed | Interpretation |
|------|--------|----------|----------------|
| Contact | 993 | 1,048 | Included referenced contacts after skipping non-TDoc inputs |
| Spec | 85 | 76 | An input gap produced a smaller count |
| Normalization method | Initially considered a language model | Implemented deterministic rules | Uses regular expressions and alias rules. Comparing output equivalence would require a separate check |

### Overall result

The recorded checks compared the implementation against the design as described above. For current support, check the canonical schema, generator and loader, and the latest run output together.

---

## Related documents

- [Phase 1 overview](README.md)
- [TDoc ontology specification](design-spec/tdoc_ontology_specs(Tdoc_list).md)
