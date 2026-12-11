# Step 1. Parse CRs and Cover Sheets

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-4/step1_cr_parsing.md)

## Overview

Read Change Requests (CRs) and their Cover Sheets to extract change rationale, summaries, consequences if not approved, cross-spec impact, and CR Pack membership. The counts below describe a recorded run with 8,874 CR documents and 805 Cover Sheets.

### Save and recover output files

After parsing, [Step 2](step2_neo4j_loading.md) runs `03_generate_cr_jsonld.py`. It generates and serializes all four output files before replacing them in sequence. These are `crpacks.jsonld`, `cr_extensions.jsonld`, `section_extensions.jsonld`, and `spec_dynamic.jsonld`. If saving raises an exception or `KeyboardInterrupt`, it rolls back files already replaced to restore the previous set. The parsing JSON files and the later Neo4j load are separate stages.

After a forced process termination or power failure, check the four files and the build state before rerunning.

## Stages

| Stage | Task | Status |
|-------|------|--------|
| 1-1 | Parse Cover Sheets | Complete |
| 1-2 | Parse CR documents | Complete |

## Pipeline

```
        Cover Sheets (805)                 CR documents (8,874)
                │                                   │
                ▼                                   ▼
┌───────────────────────────────┐   ┌───────────────────────────────┐
│ 01_parse_cover                │   │ 02_parse_cr_documents         │
│ - Parse tables                │   │ - Read reasonForChange        │
│ - Extract CRPack ID           │   │ - Read summaryOfChange        │
│ - Read TSG meeting            │   │ - Read consequences           │
│ - Extract CR list             │   │ - Read clausesAffected        │
│                               │   │ - Extract cross-spec links    │
│ 603 CRPack candidates         │   │ - Match tdocNumber            │
│ 5,992 CR entries              │   │ 5,939 unique CRs              │
└───────────────────────────────┘   └───────────────────────────────┘
                │                                   │
                └─────────────────┬─────────────────┘
                                  ▼
                cover_sheets.json + cr_documents.json
```

## Stage 1-1. Parse Cover Sheets

### Parsing strategy

Extract CR Pack metadata from the Cover Sheet's Word tables.

- **CR Pack ID.** Read the `RP-XXXXXX` pattern from the filename.
- **TSG meeting.** Look for the `RAN#NNN` pattern in the first five paragraphs.
- **CR list.** In each 13-column table row, look for `R2-\d{7}` in the TD# column.
- **Packs without Cover Sheets.** Collect R2 numbers from the files in the pack directory.

### Inputs

- 105 original .docx Cover Sheets in `data/corpus/tsg/RAN/formal/change-requests/RAN2/derived/`.
- 698 converted .docx Cover Sheets in `data/corpus/tsg/RAN/formal/change-requests/RAN2/derived/`.
- Two covers from the RAN3 slot, `RP-190561` and `RP-191427`, both converted from .doc and both holding RAN2 CRs.
- The 805 Cover Sheets yielded 603 unique CRPack candidates.

### RAN2 details

- Of the 803 Cover Sheets in the RAN2 slot, 698 are .docx conversions in `derived/`.
- Deduplicate original and converted covers by RP number.
- Of the 603 candidates, 602 were loaded into Neo4j. RP-232569 had no member CRs and was omitted to honor `hasCR` 1..* (Spec §6). At RAN #101, the pack was reissued as RP-232667. The CR sheet lists every RP-232569 CR as `reissued`, and all 19 belong to RP-232667.

### Results

| Item | Value |
|------|-------|
| Cover Sheets | 805 |
| Unique CRPacks based on covers | 603 (602 loaded into Neo4j) |
| CR entries | 5,992 |
| TSG meeting extraction | 603/603 (100%) |

> **Packs in another WG slot.** If a RAN2 CR is filed under another WG, read that pack's Cover Sheet as well. `01_parse_cover_sheets.py` calls `foreign_packs` in `scripts/tsg/RAN/formal/common/cr_other_wg.py` to find these packs. The recorded cases were `RP-190561` and `RP-191427` in the RAN3 slot. The cover parser reads only rows with an R2 number, yielding one RAN2 CR row per pack and no RAN3 rows. Without these covers, both CRPack nodes would lack `tsgMeeting`.

> **Cover-only CRs.** When a CR has no document and appears only on a cover, place it in the pack with the highest TSG meeting disposition. If the highest disposition is `not listed` (the pack appears on the CR sheet but the CR does not) or `not a pack`, do not assign a pack. See `generate_crpacks` in `03_generate_cr_jsonld.py`. The cover for RAN #81 RP-181941 lists `R2-1813223`, but the CR sheet has no such row for RP-181941 and there is no CR document record. This was the only such RAN2 exclusion.

### Output

`ontology/output/tsg/RAN/formal/parsed_cr/RAN2/cover_sheets.json`

---

## Stage 1-2. Parse CR documents

### Parsing strategy

Read metadata from the CR form table.

- **tdocNumber.** Read `R2-\d{7}` from the filename or search inside the document.
- **CR form table.** `cr_form.is_form_table` identifies tables with at least two body field-label cells from Reason for change, Summary of change, Consequences if not approved, and Clauses affected. The form body needs at least 10 rows. If empty paragraphs divide the form across tables, count rows from the adjacent tables with label cells in `cr_form.form_block`.
- **Fields.** Extract `reasonForChange`, `summaryOfChange`, `consequencesIfNotApproved`, and `clausesAffected`.
- **Cross-spec impact.** Classify Core, Test, and O&M entries from “Other specs affected.” `cr_form.text_specs` reads specification numbers and part suffixes and checks them against Phase 0 TS/TR `source/` slot names. If the number exists as written, keep it. Otherwise, remove leading zeros from the suffix only if the resulting number exists. For example, correct the typo `38.101-01` to `38.101-1`. Keep valid `38.817-01` and `38.718-01-01` as written, and read `38.213-38.214` as two numbers.

### Select the CR form table

A form table has at least two field-label cells. The parser matches the label prefix, which was sufficient for six forms with slightly different label text. For tracked deletions, it uses the label's position in the form. See `scripts/tsg/RAN/formal/common/cr_form.py`. If an empty paragraph splits one form across two tables, `cr_form.form_block` includes tables adjacent to the form table when no paragraph with text separates them.

`find_cr_form_table` counts only rows from tables that have a body field-label cell. Rows in metadata-only tables with fields such as Title, Source, Release, and Date do not contribute to the minimum of 10 rows. A 14-row form split into 5+9, or a form with a Date cell split into 6+8, returns `CR Form Table not found` when the first table only contains metadata and the field-label table contributes fewer than 10 rows.

**WG input check.** All 8,874 documents in this WG's recorded input opened, and none had this unsupported layout. `cr_form.form_fields` has no minimum row count, but Phase 4 calls it only after finding a form table, so the metadata also remains unavailable for these layouts.

**Phase-specific difference.** The RAN5 Phase 8 chunk parser's `_form_table` in `01_parse_cr_chunks.py` uses the first table with a CR form field-label cell, without a minimum row count. It can read the four body fields and the title and classification from `form_fields` for these layouts. `scripts/tsg/RAN/formal/common/phase-4/test_cr_form_split_boundary.py` exercises accepted and rejected layouts in all five WG parsers.

### Fill empty fields by position

If `cr_form.labelled_value` returns an empty value, use `form_value` in `scripts/tsg/RAN/formal/common/cr_form_slot.py` to read the field by position. The candidate value lies between its field label and the next label in the template. It is valid only when exactly one row in that interval contains text and that row is not help text.

**Examples.** This finds values when the final “Clauses affected” label was deleted, a label was damaged (such as `lauses affected:` or `Summfary of change:`), or an author left the label row blank and entered the value immediately below it. When a field has a label but the next field's label is missing, the parser avoids using that interval because it could contain the next field's value. R4-2108478, for example, deletes “Clauses affected” and places its value below “Consequences if not approved.” The position-based pass fills empty fields only and does not overwrite values already read by label.

**WG fill results.** The parser filled two fields. It recovered `summaryOfChange` in R2-2006178, where the label was damaged, and `clausesAffected` in R2-2206883, where the final label was deleted.

> **Word conversions.** LibreOffice can recalculate `DOCPROPERTY` fields for the cover Title and Work item code from document properties. It can then insert stale template values where the original Word result was blank. When a converted file has a same-named original `.doc`, `form_title` in `scripts/tsg/RAN/formal/common/cr_word_title.py` restores the original Title cell text. `form_work_item` restores the source work-item text only when the cell has an empty field result or nested fields. Conversion can truncate text after the end of the inner field. In RAN5 `R5-205899`, for instance, `TEI14_Test, LTE_V2X-UEConTest` ends in `…UEConTes` after conversion. Restricting the fallback avoids reading deleted tracked text from the original `.doc` body, such as `NR_HST-coreCore` in RAN4 `R4-2108257`. This WG's recorded run changed zero titles and zero work-item values.

### Input

- 8,872 original or converted .docx CR files in `data/corpus/tsg/RAN/formal/change-requests/RAN2/derived/`, plus two RAN2 CRs in the RAN3 slot (`cr_other_wg)). The total of 8,874 files produced 5,939 unique `tdocNumber` values.

### RAN2 fix for false Cover Sheet matches

The test changed from `'cover' in f.name.lower()` to `f.name.lower().endswith('_cover.docx')`.

Filenames containing “Recovery,” “Coverage,” or “discovery” previously matched the broad test and were incorrectly excluded. The recorded input included 28 such .docx files, and the parser read all of them as CRs.

### Exclusions

| Exclusion | Reason |
|-----------|--------|
| `*_cover.docx` | Cover Sheets processed by script 01 |
| `RP-XXXXXX.docx` | Pack cover documents (Spec §7.2) |

> The cover distinction between Phases 4 and 8 follows the [shared CR input and Cover Sheet rules](../../../../build/standards/extraction_policy.md#cr-parser-inputs).

> The [shared CR input and Cover Sheet rules](../../../../build/standards/extraction_policy.md#cr-parser-inputs) also cover errors opening documents and the retention of `unconverted_doc` records.

> **Duplicate CRs across packs.** In `scripts/tsg/RAN/formal/common/tsg_cr_decision.py`, `deduplicate_by_tdoc` prefers an error-free record, then the pack with the highest TSG meeting disposition rank, then the first by path. It reads each pack/WG-document pair from the CR sheet of the TDoc list, `TDoc_List_Meeting_RAN#NN_*.xlsx`, in the TSG RAN meeting report ZIP. RAN #89-e reissued RP-201924 and RP-201931 as RP-201963 and RP-201989. RAN #101 reissued RP-232569 as RP-232667. The sheet marks CRs in the previous packs as `reissued` and those in the later packs as `approved`. For example, it marks `R2-2007076` as `reissued` under RP-201931 and `approved` under RP-201989. Selecting by path alone would choose the older pack. The highest pack number in the meeting is not always the right one either. At RAN #102, `R2-2312108` is `approved` under RP-233881 and absent from the RP-233940 rows. `R2-2313735` is `not pursued` under RP-233887 and `approved` under RP-233940. The RAN #111 and #112 report ZIPs lack a TDoc list, so those packs have unknown dispositions and fall back to path order.

> **Historical IDs in filenames.** Ignore the TDoc number immediately after `Rev of`, `revised`, `replaces`, `based on`, or `was` (`_FILENAME_EARLIER`), because it refers to an earlier document. The RAN2 filenames put the earlier number after the current number, as in `38331_CR0963r2_(Rel-15)_R2-1902784-rev-of-R2-1902581.docx`. This rule did not change any RAN2 records.

> **Documents attached to a CR.** A document in a pack's CR directory, `RP-NNNNNN/R2-NNNNNNN/`, is excluded as an attachment if it has a different ID and a record exists for the directory's own CR ID. See `scripts/tsg/RAN/formal/common/cr_attachments.py`. Excluded paths are stored under `cr_folder_attachments`. There were no such documents in RAN2.

> **Documents without a CR form.** `cr_attachments.split_no_form` excludes documents when no record under their TDoc number contains a CR form, even if they are in a pack directory. It records each excluded path and TDoc number under `no_cr_form`. Otherwise, a record whose only result is `CR Form Table not found` would get a CR extension and `hasCR` membership, and the loader would add `:CR` to its Phase 1 TDoc. The attachment rule above only checks records with an ID that differs from the directory name, so it does not detect this case. RAN2 had none (`no_cr_form` 0). Phase 8 uses the same metadata path to exclude such documents from chunks.

> **CRs filed under another WG.** `collect` in `scripts/tsg/RAN/formal/common/cr_other_wg.py` uses the first WG number in the filename to determine which WG owns a CR. For example, RAN3 packs `RP-190561` and `RP-191427` contain 36.300 CR1229 (`R2-1902764`) and CR1239r1 (`R2-1908521`). RAN2 parses both as its own CRs. The pack IDs and releases still come from the RAN3 slot and both are Rel-15. The RAN3 parser omits those CRs and records them in `other_wg_cr`. Routing by slot alone would cause both parsers to miss them. Like other 36-series CRs without indexed sections, these have no `MODIFIES_SECTION` links because 36.300 is outside the RAN2 Phase 3 section index.

> **Identify the CR version.** `tsg_cr_decision.correct_identity` checks the specification, CR number, and release against the TSG meeting CR sheet's pack/WG-document pair. The filename, form header, and `Release:` field can each contain errors. The CR number and release follow the sheet. If the filename and form header agree on the specification, keep that specification even if the sheet disagrees. `registry_identity_corrections` records changed values as [parsed value, sheet value]. `registry_identity_kept_spec` records specification values retained despite a discrepancy, and `registry_identity_unlisted` counts CRs without a matching sheet row. The RAN2 run corrected nine CRs. It filled missing CR numbers for `R2-1817183` (0333), `R2-1817186` (0342), and `R2-1908377` (1118). It changed parsed numbers for `R2-1812987` from 1612 to 1621, `R2-2102108` from 2499 to 2449, `R2-2402015` from 0828 to 0829, and `R2-2501602` from 5275 to 5282. It also changed two specifications, `R2-2313679` from 38.240 to 38.340 and `R2-2509461` from 38.311 to 38.300. The filenames and form headers disagreed, so the parser used the CR sheet values. `registry_identity_kept_spec` was empty and 291 CRs had no matching sheet row.

### Results

| Item | Value |
|------|-------|
| CR documents | 8,874 |
| Unique CRs | 5,939 |
| Duplicates removed | 2,816 |
| tdocNumber extraction failures | 119, all direct TSG submissions with a CR form in `tsg_direct_cr`. Two have `revision_of`. No document-open errors |
| Documents excluded for missing a CR form | 0 (`no_cr_form`) |
| CRs with specification, CR number, or release corrected against the sheet | 9 (0 retained differing specifications, 291 CRs without a matching sheet row) |

### Field coverage

| Field | Coverage |
|-------|----------|
| reasonForChange | 5,939/5,939 (100.0%) |
| summaryOfChange | 5,938/5,939 (99.98%) |
| consequencesIfNotApproved | 5,928/5,939 (99.8%) |
| clausesAffected | 5,922/5,939 (99.7%) |
| Cross-spec relationships | 1,199/5,939 (20.2%) |

### Output

`ontology/output/tsg/RAN/formal/parsed_cr/RAN2/cr_documents.json`

## Scripts

| Script | Purpose | Order |
|--------|---------|-------|
| `scripts/tsg/RAN/formal/RAN2/phase-4/cr-parser/01_parse_cover_sheets.py` | Parse Cover Sheets | 1 |
| `scripts/tsg/RAN/formal/RAN2/phase-4/cr-parser/02_parse_cr_documents.py` | Parse CR documents | 2 |

## Run the scripts

```bash
# 1. Parse Cover Sheets
python scripts/tsg/RAN/formal/RAN2/phase-4/cr-parser/01_parse_cover_sheets.py

# 2. Parse CR documents
python scripts/tsg/RAN/formal/RAN2/phase-4/cr-parser/02_parse_cr_documents.py
```

## File locations

```
data/corpus/tsg/RAN/formal/change-requests/RAN2/derived/Rel-*/  # Inputs: original .docx or documents converted from .doc
ontology/output/tsg/RAN/formal/parsed_cr/RAN2/                 # Intermediate outputs
├── cover_sheets.json
└── cr_documents.json
```

## Change history

| Date | Change |
|------|--------|
| 2026-04-01 | Parsed 590 Cover Sheets into 563 CRPack candidates |
| 2026-04-01 | Parsed 5,736 CR documents into 5,668 unique CRs |
| 2026-04-01 | Replaced `'cover' in name` with `endswith('_cover.docx')`, recovering 25 files |
| 2026-09-23 | Recorded CRPack increasing from 550 to 561, with just two candidates omitted for having no members. Duplicates removed changed from 68 to 73 and `tdocNumber` extraction failures from 29 to 37, as recorded in `cr_documents.json` metadata |
| 2026-10-16 | Reparsed 803 covers into 601 candidates and 598 loaded CRPack nodes. Parsed 8,872 CR documents into 5,937 unique CRs with 119 `tdocNumber` extraction failures, all recorded as `tsg_direct_cr` |
| 2026-10-16 | Ranked packs by TSG meeting TDoc List dispositions and excluded cover-only `not listed` CRs. Forty CRs moved from RP-201924, RP-201931, or RP-232569 to RP-201963, RP-201989, or RP-232667, and two more changed packs at RAN #102. Excluded one cover-only CR. CRPack rose from 598 to 600 after dropping RP-232569 and adding RP-201963, RP-201989, and RP-232667. CRs stayed at 5,937 and total instances rose from 10,372 to 10,374 |
| 2026-10-16 | Added `correct_identity` and reran against the TSG meeting CR sheet. It changed nine CRs (seven CR numbers and two specifications), retained zero conflicting specifications, and found 291 unmatched CRs. Compared with prior output, CR identities, pack membership, source paths, and the CRPack set and members all matched |
| 2026-10-17 | Added `cr_other_wg` to identify CR ownership by filename and `foreign_packs` to read covers in other WG slots. Cover Sheets increased from 803 to 805, pack candidates from 601 to 603, cover CR rows from 5,990 to 5,992, input CR documents from 8,872 to 8,874, and unique CRs from 5,937 to 5,939 (`R2-1902764` and `R2-1908521` in RAN3 packs). Final CRPack rose from 600 to 602 (`RP-190561` from RAN #83 and `RP-191427` from RAN #84). These two CRs and two packs were the only changes compared with the prior output |
| 2026-10-17 | Added `split_no_form` and reran. It excluded zero documents and left the CR records unchanged, adding only the empty `no_cr_form` metadata field |
