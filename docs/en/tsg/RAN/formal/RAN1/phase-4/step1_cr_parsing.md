# Step 1. Parse CRs and generate JSON-LD

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-4/step1_cr_parsing.md)

## Overview

The parser reads Change Requests (CRs) and their Cover Sheets to extract change rationale, summaries, consequences if not approved, cross-spec impact, and CR Pack membership. It generates JSON-LD instances from those records. A recorded run used 2,795 CR documents and 650 Cover Sheets.

The counts, coverage, and validation results below describe that run. For a new input scope, run parsing, generation, and validation together and review the local results.

### Save and recover output files

`03_generate_cr_jsonld.py` generates and serializes all four output files before replacing them in sequence. These are `crpacks.jsonld`, `cr_extensions.jsonld`, `section_extensions.jsonld`, and `spec_dynamic.jsonld`. If saving raises an exception or `KeyboardInterrupt`, it rolls back files already replaced to restore the previous set. The parsed Cover Sheet and CR document JSON files and the later Neo4j load are separate stages.

After a forced process termination or power failure, check the four files and the build state before rerunning.

## Stages

| Stage | Task | Status |
|-------|------|--------|
| 1-1 | Parse Cover Sheets | Complete |
| 1-2 | Parse CR documents | Complete |
| 1-3 | Generate JSON-LD instances | Complete |
| 1-4 | Validate JSON-LD | Complete |

## Pipeline

```
        Cover Sheets (650)                 CR documents (2,795)
                │                                   │
                ▼                                   ▼
┌───────────────────────────────┐   ┌───────────────────────────────┐
│ 01_parse_cover                │   │ 02_parse_cr_documents         │
│ - Parse tables                │   │ - Read reasonForChange        │
│ - Extract CRPack ID           │   │ - Read summaryOfChange        │
│ - Read TSG meeting            │   │ - Read consequences           │
│ - Extract CR list             │   │ - Read clausesAffected        │
│                               │   │ - Extract cross-spec links    │
│ 525 CRPack candidates         │   │ - Match tdocNumber            │
│ 2,132 CR entries              │   │ 2,120 unique CRs              │
└───────────────────────────────┘   └───────────────────────────────┘
                │                                   │
                └─────────────────┬─────────────────┘
                                  ▼
           ┌─────────────────────────────────────────────┐
           │ 03_generate_cr_jsonld                       │
           │ - 522 CRPack instances                      │
           │ - 2,120 CR extensions                       │
           │ - 1,621 section extensions                  │
           │ - 7 dynamic Spec instances                  │
           │ - Link Phase 1 and 3 reference data         │
           └─────────────────────────────────────────────┘
                                  │
                                  ▼
           ┌─────────────────────────────────────────────┐
           │ 04_validate_cr_jsonld                       │
           │ - Check integrity (ID patterns and types)   │
           │ - Check counts                              │
           │ - Check relationship consistency            │
           │ Recorded result: all checks passed          │
           └─────────────────────────────────────────────┘
                                  │
                                  ▼
          JSON-LD instances (4,270 across 4 files, 3.5 MB)
```

## Stage 1-1. Parse Cover Sheets

### Parsing strategy

Read CR Pack metadata from the Cover Sheet's Word tables.

- **CR Pack ID.** Use the pack directory name, `RP-XXXXXX`.
- **TSG meeting.** Search the first five paragraphs for “RAN Meeting #N” and normalize it to `RAN#N`.
- **CR list.** Read the CR number, specification, and revision from each row.
- **Deduplication.** If multiple Cover Sheets share the same RP number, retain the first in `source_path` order, which sorts by release directory.

### Input

```
data/corpus/tsg/RAN/formal/change-requests/RAN1/derived/Rel-*/TSG/RP-XXXXXX/
```

### Results

| Item | Value |
|------|-------|
| Cover Sheets | 650 |
| Unique CRPack candidates | 525 |
| CR entries | 2,132 |
| TSG meeting extraction | 525/525 |
| CRPack candidates with errors | 0 |

> These are metadata counts from `cover_sheets.json`. The parser left out 59 directories without a cover or any R1 CR, each containing just one CR submitted directly to the TSG. This follows the `hasCR` cardinality of 1..* in `collect_packs_without_covers` and matches RAN2, RAN3, and RAN4. Of the 525 candidates, three earlier packs lost all member CRs when the same files were reissued under new RP numbers. The JSON-LD stage left them out, producing 522 CRPack instances. See the [overview](README.md) and [Step 2](step2_neo4j_loading.md).

## Stage 1-2. Parse CR documents

### Parsing strategy

Read metadata from the Word tables on each CR cover page.

- **tdocNumber.** Prefer the `R1-XXXXXXX` pattern in the filename. If absent, inspect the “3GPP TSG” line in the cover's first eight paragraphs outside tables. If the document has a CR form, then try the first WG number before the change markup. Finally, try the CR row on the pack's Cover Sheet.
- **reasonForChange.** Text in the “Reason for change” cell.
- **summaryOfChange.** Text in the “Summary of change” cell.
- **consequencesIfNotApproved.** Text in the “Consequences if not approved” cell.
- **clausesAffected.** Map “Clauses affected” cell text to section IDs.
- **Cross-spec impact.** Classify Core, Test, and O&M entries from “Other specs affected.” `cr_form.text_specs` reads specification numbers and part suffixes and checks them against Phase 0 TS/TR `source/` slot names. If the number exists as written, keep it. Otherwise, remove leading zeros from the suffix only if the resulting number exists. For example, correct the typo `38.101-01` to `38.101-1`. Keep valid `38.817-01` and `38.718-01-01` as written, and read `38.213-38.214` as two numbers.

### Select the CR form table

A form table has at least two field-label cells. The parser recognizes a label by its prefix and can use the form field position when a label has irregular spacing, full-width characters, or tracked deletions. See `scripts/tsg/RAN/formal/common/cr_form.py`. In 34 documents, an empty paragraph splits one form across two tables. In R1-2213012, for example, “Consequences if not approved” starts the second table. `cr_form.form_block` treats tables adjacent to the form table as part of the same form when no paragraph with text separates them.

`find_cr_form_table` counts only rows from tables that have a body field-label cell. Rows in metadata-only tables with fields such as Title, Source, Release, and Date do not contribute to the minimum of 10 rows. A 14-row form split into 5+9, or a form with a Date cell split into 6+8, returns `CR Form Table not found` when the first table only contains metadata and the field-label table contributes fewer than 10 rows.

**WG input check.** All 2,795 documents in this WG's recorded input opened, and none had this unsupported layout. `cr_form.form_fields` has no minimum row count, but Phase 4 calls it only after finding a form table, so the metadata also remains unavailable for these layouts.

**Phase-specific difference.** The RAN5 Phase 8 chunk parser's `_form_table` in `01_parse_cr_chunks.py` uses the first table with a CR form field-label cell, without a minimum row count. It can read the four body fields and the title and classification from `form_fields` for these layouts. `scripts/tsg/RAN/formal/common/phase-4/test_cr_form_split_boundary.py` exercises accepted and rejected layouts in all five WG parsers.

### Fill empty fields by position

If `cr_form.labelled_value` returns an empty value, use `form_value` in `scripts/tsg/RAN/formal/common/cr_form_slot.py` to read the field by position. The candidate value lies between its field label and the next label in the template. It is valid only when exactly one row in that interval contains text and that row is not help text.

**Examples.** This finds values when the final “Clauses affected” label was deleted, a label was damaged (such as `lauses affected:` or `Summfary of change:`), or an author left the label row blank and entered the value immediately below it. When a field has a label but the next field's label is missing, the parser avoids using that interval because it could contain the next field's value. R4-2108478, for example, deletes “Clauses affected” and places its value below “Consequences if not approved.” The position-based pass fills empty fields only and does not overwrite values already read by label.

**WG fill results.** This pass filled zero fields here. The check reopened 22 CRs with at least one empty body field using the parser's own document opener.

> **Word conversions.** LibreOffice can recalculate `DOCPROPERTY` fields for the cover Title and Work item code from document properties. It can then insert stale template values where the original Word result was blank. When a converted file has a same-named original `.doc`, `form_title` in `scripts/tsg/RAN/formal/common/cr_word_title.py` restores the original Title cell text. `form_work_item` restores the source work-item text only when the cell has an empty field result or nested fields. Conversion can truncate text after the end of the inner field. In RAN5 `R5-205899`, for instance, `TEI14_Test, LTE_V2X-UEConTest` ends in `…UEConTes` after conversion. Restricting the fallback avoids reading deleted tracked text from the original `.doc` body, such as `NR_HST-coreCore` in RAN4 `R4-2108257`. This WG's recorded run changed zero titles and zero work-item values.

> The cover distinction between Phases 4 and 8 follows the [shared CR input and Cover Sheet rules](../../../../build/standards/extraction_policy.md#cr-parser-inputs).

> The [shared CR input and Cover Sheet rules](../../../../build/standards/extraction_policy.md#cr-parser-inputs) also cover errors opening documents and the retention of `unconverted_doc` records.

> **Duplicate CRs across packs.** In `scripts/tsg/RAN/formal/common/tsg_cr_decision.py`, `deduplicate_by_tdoc` prefers an error-free record, then the pack with the highest TSG meeting disposition rank, then the first by path. It reads each pack/WG-document pair from the CR sheet of the TDoc list, `TDoc_List_Meeting_RAN#NN_*.xlsx`, in the TSG RAN meeting report ZIP. RAN #108 reissued RP-251576 as RP-251836. The sheet marks `R1-2504980` as `reissued` under RP-251576 and `approved` under RP-251836. Selecting by path alone would choose the older pack. The RAN #111 and #112 report ZIPs lack a TDoc list, so those packs have unknown dispositions and fall back to path order.

> **Historical IDs in filenames.** Ignore the TDoc number immediately after `Rev of`, `revised`, `replaces`, `based on`, or `was` (`_FILENAME_EARLIER`), because it refers to an earlier document. Read the current number from the document header instead. This rule did not affect the recorded RAN1 input. For example, RAN4 RP-252400 includes a file named `Rev of R4-2509437 CR on fragmented carriers TR_v2_HW_EAB.docx` with current ID `R4-2511845` in its header.

> **Documents attached to a CR.** A document in a pack's CR directory, `RP-NNNNNN/R1-NNNNNNN/`, is excluded as an attachment if it has a different ID and a record exists for the directory's own CR ID. See `scripts/tsg/RAN/formal/common/cr_attachments.py`. Excluded paths are stored under `cr_folder_attachments`. There were no such documents in RAN1.

> **Documents without a CR form.** `cr_attachments.split_no_form` excludes documents when no record under their TDoc number contains a CR form, even if they are in a pack directory. It records each excluded path and TDoc number under `no_cr_form`. Otherwise, a record whose only result is `CR Form Table not found` would get a CR extension and `hasCR` membership, and the loader would add `:CR` to its Phase 1 TDoc. The attachment rule above only checks records with an ID that differs from the directory name, so it does not detect this case. The RAN1 exclusion was `Clause7.3_R1-2601731/R1-2601731.docx` in RP-260581. Phase 1 classified R1-2601731 as the `discussion` document “Ambient IoT evaluation results spreadsheet for TR38.769.” The pack cover lists only R1-2601732 (38.769 CR0001) and R1-2601735 (38.769 CR0002). The folder also contains evaluation results in `Clause7.3.xlsx`, and the affected clauses in CR0002 include `7.3 (new)`. This identifies the document as an attachment for the section introduced by CR0002. Phase 8 uses the same metadata path to exclude it from chunks.

> **Identify the CR version.** `tsg_cr_decision.correct_identity` checks the specification, CR number, and release against the TSG meeting CR sheet's pack/WG-document pair. The filename, form header, and `Release:` field can each contain errors. The CR number and release follow the sheet. If the filename and form header agree on the specification, keep that specification even if the sheet disagrees. `registry_identity_corrections` records changed values as [parsed value, sheet value]. `registry_identity_kept_spec` records specification values retained despite a discrepancy, and `registry_identity_unlisted` counts CRs without a matching sheet row. The RAN1 run corrected seven CRs. It filled missing CR numbers for `R1-1909622` (0039) and `R1-2405624` (0574), changed the parsed number from 0058 to 0060 for `R1-1909854`, and corrected four releases. `R1-1814160` changed from Rel-16 to Rel-15. `R1-2310448`, `R1-2310669`, and `R1-2312720` changed from Rel-17 to Rel-18. `registry_identity_kept_spec` was empty and 93 CRs had no matching sheet row.

### Results

| Item | Value |
|------|-------|
| CR documents | 2,795 |
| Unique CRs | 2,120 |
| Duplicates removed | 615 |
| tdocNumber extraction failures | 59, all direct TSG submissions with a CR form (`tsg_direct_cr` 59) |
| Documents excluded for missing a CR form | 1 (`no_cr_form`: R1-2601731) |
| CRs with specification, CR number, or release corrected against the sheet | 7 (0 retained differing specifications, 93 CRs without a matching sheet row) |

### Field coverage (recorded run, 2,120 unique CRs)

| Field | Coverage |
|-------|----------|
| reasonForChange | 2,120/2,120 (100.0%) |
| summaryOfChange | 2,118/2,120 (99.9%) |
| consequencesIfNotApproved | 2,116/2,120 (99.8%) |
| clausesAffected | 2,099/2,120 (99.0%) |
| Cross-spec relationships | 296/2,120 (14.0%) |

## Stage 1-3. Generate JSON-LD instances

### Generation order

| Order | Instance | Count | Reference input |
|-------|----------|-------|-----------------|
| 1 | CRPack | 522 | Cover Sheets and pack directories with at least one member CR |
| 2 | CR extension | 2,120 | Match Phase 1 CR and TDoc types by `tdocNumber` (120,722 IDs) |
| 3 | Section extension | 1,621 | Match Section nodes (3,949 release-keyed IDs) |
| 4 | Dynamic Spec | 7 | New specifications absent from the 76 Phase 1 Spec nodes |

> **Cover-only CRs.** When a CR has no document and appears only on a cover, place it in the pack with the highest TSG meeting disposition. If the highest disposition is `not listed` (the pack appears on the CR sheet but the CR does not) or `not a pack`, do not assign a pack. See `generate_crpacks` in `03_generate_cr_jsonld.py`. The RAN #108 cover for RP-251576 includes `R1-2505066` (36.211 CR0577), but the RP-251576 sheet rows name only `R1-2504970`, `R1-2504980`, `R1-2504987`, and `R1-2504993`, and no CR document record exists for `R1-2505066`. Two RAN1 cover-only CRs were omitted for this reason, `R1-2505066` in RP-251576 and `R1-2505067` in RP-251587.

### ID patterns (Spec §6)

| Class | Pattern | Example |
|-------|---------|---------|
| CRPack | `{rpNumber}` | `RP-252634` |
| CR extension | `{tdocNumber}` | `R1-2504971` (existing Phase 1 CR node) |

### Output files

| File | Size | Instances | Description |
|------|------|-----------|-------------|
| `crpacks.jsonld` | 142 KB | 522 | CRPack nodes |
| `cr_extensions.jsonld` | 3,102 KB | 2,120 | CR property extensions |
| `section_extensions.jsonld` | 343 KB | 1,621 | Inverse `modifiedByCR` relationships on sections |
| `spec_dynamic.jsonld` | 1 KB | 7 | Dynamic Spec nodes |
| **Total** | **About 3,588 KB** | **4,270** | |

## Stage 1-4. Validate JSON-LD

### Validation rules

| Category | Rule | Checks | Recorded outcome |
|----------|------|-------:|------------------|
| Integrity | CRPack `@id` pattern, `@type`, and presence of `crPackId` (522 × 3) | 1,566 | PASS |
| Integrity | CR `@id` pattern | 2,120 | PASS |
| Integrity | Section `@id` pattern | 1,621 | PASS |
| Integrity | Dynamic Spec `@id` pattern | 7 | PASS |
| Statistics | Unique CRPack, CR, and section extension IDs, CR extension minimum and maximum counts, minimum CRPack count, and at least 80% coverage for `reasonForChange` and `summaryOfChange` | 8 | PASS |
| Pack | Generated CRPacks are a subset of cover candidates. Omitted candidates have zero member CRs. Generated packs have at least one `hasCR` edge (Spec §6, `hasCR` 1..*) | 3 | PASS |
| Relationships | Verify the `belongsToCRPack` target, symmetry of `hasCR` and `belongsToCRPack`, the `affectsSpec` target, the `modifiesSection` target in release-aware Phase 3 sections, and symmetry of `modifiesSection` and `modifiedByCR` | 5 | PASS |
| **Total** | | **5,330** | **PASS 5,330/5,330** |

The pack count is lower than the number of unique cover candidates because three candidates have no member CRs and `hasCR` requires at least one. The validator checks section foreign keys against the release-aware Phase 3 output at `instances/phase-3/RAN1/release-aware/sections.jsonld`. All 6,141 `modifiesSection` references would appear missing if compared with a snapshot predating release-keyed IDs.

## Scripts

| Script | Purpose | Order |
|--------|---------|-------|
| `scripts/tsg/RAN/formal/RAN1/phase-4/cr-parser/01_parse_cover_sheets.py` | Parse Cover Sheets | 1 |
| `scripts/tsg/RAN/formal/RAN1/phase-4/cr-parser/02_parse_cr_documents.py` | Parse CR documents | 2 |
| `scripts/tsg/RAN/formal/RAN1/phase-4/cr-parser/03_generate_cr_jsonld.py` | Generate JSON-LD | 3 |
| `scripts/tsg/RAN/formal/RAN1/phase-4/cr-parser/04_validate_cr_jsonld.py` | Validate JSON-LD | 4 |

## Run the scripts

```bash
# 1. Parse Cover Sheets
python3 scripts/tsg/RAN/formal/RAN1/phase-4/cr-parser/01_parse_cover_sheets.py

# 2. Parse CR documents
python3 scripts/tsg/RAN/formal/RAN1/phase-4/cr-parser/02_parse_cr_documents.py

# 3. Generate JSON-LD
python3 scripts/tsg/RAN/formal/RAN1/phase-4/cr-parser/03_generate_cr_jsonld.py

# 4. Validate JSON-LD
python3 scripts/tsg/RAN/formal/RAN1/phase-4/cr-parser/04_validate_cr_jsonld.py
```

## File locations

```
data/corpus/tsg/RAN/formal/change-requests/RAN1/derived/Rel-*/  # Inputs: CR documents and Cover Sheets
ontology/
├── output/tsg/RAN/formal/
│   ├── parsed_cr/RAN1/                        # Intermediate: cover_sheets.json, cr_documents.json
│   └── instances/phase-4/RAN1/                # Final: four JSON-LD files
└── schema/tdoc-ontology.ttl                   # TTL schema with Phase 4 extensions
```

## Change history

| Date | Change |
|------|--------|
| 2026-02-02 | Parsed 492 Cover Sheets into 415 CRPack instances |
| 2026-02-02 | Parsed 2,119 CR documents into 1,574 unique CRs |
| 2026-02-02 | Generated 2,567 JSON-LD instances in four files |
| 2026-02-02 | JSON-LD validation passed 3,411/3,411 checks |
| 2026-02-13 | Case-insensitive extensions picked up seven previously missed .DOCX files |
| 2026-02-13 | Reconverted 11 .doc files in Phase 0. CRs rose from 1,574 to 1,592 and instances from 2,567 to 2,625 |
| 2026-02-20 | Filtered CR Pack documents by excluding RP-XXXXXX.docx. CRs dropped from 1,592 to 1,591 and instances from 2,625 to 2,624 |
| 2026-03-20 | Parser and field normalization improvements raised CRs from 1,591 to 1,942, section extensions to 695, and total instances to 3,144. The baseline at the time was 1,942 / 695 / 501 / 6 |
| 2026-09-23 | Aligned validation with Spec §6 and release-aware Phase 3 output. Replaced equality with unique cover counts with pack candidate checks and checked section foreign keys against release-aware output. PASS changed from 3,411/3,411 to 5,057/5,057, section extensions from 1,519 to 1,558, and CRPack measured 485 |
| 2026-10-16 | Ranked packs by TSG meeting TDoc List dispositions and excluded cover-only `not listed` CRs. Ten CRs moved from RP-251576, RP-251587, or RP-253016 to RP-251836, RP-251837, or RP-253838. Two cover-only CRs were excluded. CRPack stayed at 522, CRs at 2,121, and instances at 4,271 |
| 2026-10-16 | Added `correct_identity` and reran against the TSG meeting CR sheet. It changed seven CRs (three CR numbers and four releases), retained zero conflicting specifications, and found 94 unmatched CRs. Compared with prior output, the CR set, pack membership, source paths, and CRPack set and members all matched |
| 2026-10-17 | Matched RAN2, RAN3, and RAN4 by omitting coverless pack directories with no R1 CR. Added `cr_other_wg` to identify the WG by the filename's WG number. Pack candidates dropped from 584 to 525, erroring packs from 59 to 0, and packs omitted by JSON-LD generation from 62 to 3. Final CRPack stayed at 522, CR extensions at 2,121, and section extensions at 1,621. Validation still passed 5,331/5,331. There were no other-WG CRs in the RAN1 slots (`other_wg_cr` 0) |
| 2026-10-17 | Added `split_no_form` and reran. RP-260581's R1-2601731 was the only record removed. Unique CRs and CR extensions fell from 2,121 to 2,120, total instances from 4,271 to 4,270, unmatched CRs from 94 to 93, and validation passes from 5,331 to 5,330. The only differences from the previous output were that record and its pack membership |
