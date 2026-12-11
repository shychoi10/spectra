# Step-1: CR Parsing

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-4/step1_cr_parsing.md)

## Overview

Extract the change rationale, summary, consequences of nonapproval, cross-specification relationships, and pack structure from 4,618 CR documents and 603 cover sheets.

### Writing and recovering output files

After parsing, [Step-2](step2_neo4j_loading.md) runs `03_generate_cr_jsonld.py`. It generates and serializes `crpacks.jsonld`, `cr_extensions.jsonld`, `section_extensions.jsonld`, and `spec_dynamic.jsonld` before replacing them in order. If an exception or `KeyboardInterrupt` occurs while writing, it rolls back the replacements to restore the previous four files. Parsing to JSON and loading into Neo4j are separate stages.

After a forced process termination or power loss, check the four files and the build state before rerunning.

## Stages

| Stage | Work | Status |
|-------|------|--------|
| 1-1 | Cover sheet parsing | Complete |
| 1-2 | CR document parsing | Complete |

## Pipeline

```
Cover sheets (603)             CR documents (4,618)
        │                               │
        ▼                               ▼
┌──────────────────────┐  ┌──────────────────────────────┐
│ 01_parse_cover       │  │ 02_parse_cr_documents        │
│ - Parse Word tables  │  │ - Read reasonForChange       │
│ - Read CRPack ID     │  │ - Read summaryOfChange       │
│ - Read TSG meeting   │  │ - Read consequences          │
│ - Read CR list       │  │ - Read clausesAffected       │
│                      │  │ - Read cross-spec references │
│ 475 CRPack candidates│  │ - Match tdocNumber           │
│                      │  │ 3,038 unique CRs             │
└──────────────────────┘  └──────────────────────────────┘
        │                               │
        └───────────┬───────────────────┘
                    ▼
         cover_sheets.json + cr_documents.json
```

## Stage 1-1: Cover sheet parsing

### Parsing strategy

Read CR Pack metadata from the cover sheet's Word tables.

- **CR Pack ID** comes from the enclosing directory name, `RP-XXXXXX`.
- **TSG meeting** comes from a `RAN#NNN` match in the first five paragraphs.
- **CR list** comes from `R3-\d{6}` matches in the TD# column of the table rows.
- **Packs without a cover** use R3 numbers from the filenames in the pack directory.

### Inputs

- 603 DOCX cover sheets spanning 464 packs in `data/corpus/tsg/RAN/formal/change-requests/RAN3/derived/`.
- All are DOCX. No DOC conversion is needed, unlike RAN2.

### RAN3-specific behavior

- The 603 inputs are already DOCX. The parser uses the extracted files from `derived` directly.
- Of 475 pack candidates (464 with a cover and 11 directory-only), 463 become CRPack nodes. Twelve have no member CRs: the 11 directory-only packs and cover pack RP-233836. The `hasCR` relationship requires at least one member (design specification §6).

### Results

| Item | Value |
|------|-------|
| Cover sheet inputs | 603 (one count per release-directory file) |
| Unique CRPack candidates | 475 (463 in the final Neo4j graph) |
| CR entries | 3,155 (Rel-15 1,077, Rel-16 847, Rel-17 543, Rel-18 451, Rel-19 237) |
| TSG meetings extracted | 464/475 (11 directory-only packs). All 463 final CRPacks have a `tsgMeeting`, whose cardinality is 0..1. |

> Pack creation depends on where each CR is assigned. If the same CR appears in two pack directories, select the pack with the higher-ranked TSG meeting decision (see Stage 1-2). A candidate with no members is omitted. For the 11 directory-only packs (Rel-15 RP-201564, RP-201565, RP-201566, RP-201567, and Rel-16 RP-201536, RP-201549, RP-201551, RP-201554, RP-201556, RP-201557, RP-201558), the RAN#89-e TDoc sheet records the pack decision as `revised`. The CR sheet records the CRs there as `reissued` and lists them in new packs at the same meeting (RP-201945 through RP-201951 and RP-201953 through RP-201956). Most received `approved`, including all five RP-201564 CRs in RP-201953. The two CRs in RP-201945 received `revised`, and one in RP-201949 received `withdrawn`. RAN#102 cover pack RP-233836 was `reissued`. Its directory CRs `R3-238147` and `R3-238071` are `approved` in RP-234067, and the CR on its cover, `R3-238151`, appears in the CR sheet only for RP-233835. These twelve packs therefore have no member CRs.

> For CRs listed only on a cover, choose the pack with the best TSG meeting decision. If the best result is `not listed` or `not a pack`, leave the CR out of all packs (`generate_crpacks` in `03_generate_cr_jsonld.py`). All 3,038 RAN3 CRs listed on covers have document records, so this rule excludes none.

### Output

`ontology/output/tsg/RAN/formal/parsed_cr/RAN3/cover_sheets.json`

---

## Stage 1-2: CR document parsing

### Parsing strategy

Read metadata from the change request form table.

- **tdocNumber** comes from an `R3-\d{6}` match in the filename, or the document if the filename does not match.
- **CR form table** selection requires at least two of the standard body field labels (`cr_form.is_form_table`). Apply the ten-row minimum to the form body as a whole. For forms split by empty paragraphs, count rows from adjoining tables with field labels in `cr_form.form_block`.
- **Fields** are `reasonForChange`, `summaryOfChange`, `consequencesIfNotApproved`, and `clausesAffected`.
- **Cross-specification references** use the Core, Test, or O&M type from the affected-specifications cell. Read the number with any part suffix and match a known specification using Phase-0 TS/TR `source/` slot names (`cr_form.text_specs`). Prefer an exact match. Remove a leading zero from the suffix only when that yields a known number. The known typo `38.101-01` resolves to `38.101-1`. Keep valid numbers such as `38.817-01` and `38.718-01-01`. Read `38.213-38.214` as two numbers.

### Selecting the CR form table

A form table has at least two field-label cells. The parser applies NFKC normalization and matches label prefixes. This recovered one form using fullwidth text and one with a misspelled summary label. When tracked changes remove a label, it uses the field's position in the form (`scripts/tsg/RAN/formal/common/cr_form.py`). A form split across two tables by an empty paragraph still counts as one form. The `cr_form.form_block` includes the form table and adjacent tables without an intervening nonempty paragraph.

The ten-row minimum applies only to tables in that block containing a body field label (`find_cr_form_table`). Rows containing metadata alone (such as Title, Source, Release, and Date) do not count. If only the first table contains metadata and the labeled tables total fewer than ten rows, the parser returns `CR Form Table not found`. Examples of that layout include splits of 5+9 in a 14-row form and 6+8 in a form with a Date cell.

**RAN3 input check.** The parser opened all 4,618 input documents and found none with that layout. `cr_form.form_fields` has no minimum row count, but Phase 4 calls it only after finding the form table, so metadata is not recovered in that case either.

**Difference by phase.** RAN5 Phase 8 selects the first table with form field labels without applying a row minimum (`_form_table` in `01_parse_cr_chunks.py`). It reads the four body fields and the title and category via `form_fields`, including for this layout. `scripts/tsg/RAN/formal/common/phase-4/test_cr_form_split_boundary.py` fixes expectations for accepted and rejected layouts across all five parsers.

### Recovering empty field values by position

If the label-based reader `cr_form.labelled_value` produces no value, use the field location via `form_value` in `scripts/tsg/RAN/formal/common/cr_form_slot.py`. The start and end are the field's label row and the label row of the next field in the template. Accept the range only when there is exactly one nonempty row and it is not a help row.

**Examples.** Position-based recovery handles a removed label in the last affected-clauses field, a damaged label, or a label row that is empty with the value immediately below it. If the next field's label is missing, the parser does not infer the boundary. Otherwise it could read the next field's value as part of the current one. R4-2108478 illustrates this with the affected-clauses value placed below the consequences field after its own label was removed. The position-based reader fills gaps and leaves values already read by label intact.

**RAN3 results.** The fallback filled no fields. This was measured by reopening all 77 CRs with at least one empty body field through the parser's document reader.

> When LibreOffice converts a CR, it recalculates `DOCPROPERTY` fields in the form's Title and Work item code cells. A stale template property can populate a field that Word left empty. If a converted file has a matching original DOC, restore the title from the original Title cell with `form_title` in `scripts/tsg/RAN/formal/common/cr_word_title.py`. Restore the work item through `form_work_item` only when the original work item cell contains an empty field result or nested fields. In the nested case, conversion can omit the text after the inner field ends, as in RAN5 `R5-205899`. The work-item restriction avoids copying text marked for deletion in the DOC, as seen in RAN4 `R4-2108257`. Neither field changed in RAN3.

### Inputs

- 4,618 DOCX CR documents in `data/corpus/tsg/RAN/formal/change-requests/RAN3/derived/`. The same CR can occur in several release directories. RAN2 handles the two RAN2-numbered files among the slot's 4,620 files.
- The documents are already DOCX and require no conversion.

### Exclusions

| Exclusion | Reason |
|-----------|--------|
| `*_cover.docx` | Cover sheet processed by script 01 |

A filename with an RP number, such as `RP-XXXXXX.docx`, is retained for inspection. Files without an attributable WG number (`R3-NNNNNN`) are omitted from WG CR records. A document with a CR form and direct TSG submission remains in output metadata under `tsg_direct_cr`. The design's cover-only exclusion applies to document type rather than all RP filenames.

> Follow the [shared CR input and cover rules](../../../../build/standards/extraction_policy.md#cr-parser-inputs) for the distinction between Phase 4 and Phase 8 cover handling.

> The [shared CR input and cover rules](../../../../build/standards/extraction_policy.md#cr-parser-inputs) also cover unreadable-document reporting and preservation of `unconverted_doc`.

> When one CR is present in two pack directories, `deduplicate_by_tdoc` prefers error-free records, then the pack with the higher-ranked TSG meeting decision, then the earliest path (`scripts/tsg/RAN/formal/common/tsg_cr_decision.py`). It reads each pack/WG document pair from the CR sheet of the TSG RAN meeting report archive's TDoc list (`TDoc_List_Meeting_RAN#NN_*.xlsx`). For each of the 118 RAN3 CRs in multiple packs, the top-ranked pack also comes first by path. Two CRs require a path tiebreaker, `R3-205808` and `R3-205809`. The RAN#89-e sheet records both as `reissued` in RP-201536 and `revised` in RP-201945. Both statuses have rank 2, so RP-201945 is selected by path order. RAN#111 and RAN#112 report archives lack the TDoc list. Pack/document decisions from these meetings remain unknown and use the path tiebreaker.

> The filename parser skips numbers immediately after an earlier-version marker such as `Rev of`, `revised`, `replaces`, `based on`, or `was` (`_FILENAME_EARLIER`). Direct TSG submissions such as `RP-191430 was R3-193262.docx` and `RP-222560 was R3-225107 was R3-224873_ul_GapFR2.docx` name earlier WG versions after the current RP ID. Treating those numbers as the current TDoc would overwrite the older WG record with the TSG revision. These nine documents remain in `tsg_direct_cr` with the earlier number under `revision_of`, outside the WG CR records. If the earlier ID is also an RP number, as in `RP-222603 was RP-222539.docx`, leave `revision_of` empty.

> A document with a different number in a pack's CR folder (`RP-NNNNNN/R3-NNNNNN/`) is an attachment if a separate record exists for the enclosing CR number. Exclude attachments using `scripts/tsg/RAN/formal/common/cr_attachments.py` and record their paths under `cr_folder_attachments`. No RAN3 input met this rule.

> Reconcile a CR's specification, CR number, and release with the TSG meeting CR-sheet entry for its pack/WG document pair (`tsg_cr_decision.correct_identity`). The filename, form header, and `Release:` field can each contain mistakes. Use the sheet for the CR number and release. When the filename and form header give the same specification, keep it even if the sheet disagrees. Record corrections as [parsed value, sheet value] under `registry_identity_corrections`, retained conflicting specifications under `registry_identity_kept_spec`, and the count of documents with no matching pair under `registry_identity_unlisted`. The two RAN3 corrections were CR number 0869 to 0862 for `R3-224047` and specification 38.473 to 36.423 for `R3-230977`.

> For `R3-205801` (RP-201556 and RP-201949), the filename prefix `38.473_CR0396r2…`, form header, title, and F1AP content point to 38.473. Its CR sheet and pack cover point to 38.423 CR0396 instead. Because the preceding `R3-205799` is 38.423 CR0395 at the same meeting, the parser treats 38.423 as a sheet error and retains 38.473. RAN#89e marks its RP-201556 copy `reissued` and RP-201949 copy `withdrawn`. In the 38.423 history, RP-201949 lists CR0395 and not CR0396. CR0396 is also absent from the 38.473 history. The Phase-1 `MODIFIES` edge (CR to Spec) preserves 38.423 from the WG TDoc list. The Phase-4 `MODIFIES_SECTION` edge points to a section of 38.473. It is the only CR across RAN1–RAN3 whose two relationships disagree on the specification.

> If none of the records for a TDoc number contains a CR form, exclude the document from the CR records even if it is in a pack directory. `cr_attachments.split_no_form` records the paths and numbers under `no_cr_form`. Otherwise an error-only `CR Form Table not found` record would get a CR extension and `hasCR` membership, and the loader would apply the `:CR` label to its Phase-1 TDoc. The attachment rule above only detects documents whose number differs from the folder's. RAN3 had zero such records (`no_cr_form`). Phase 8 excludes these paths from its chunks using the same metadata.

> Determine WG ownership from the filename's first WG number rather than its storage slot (`collect` in `scripts/tsg/RAN/formal/common/cr_other_wg.py`). RAN3 packs `RP-190561` and `RP-191427` contain RAN2's 36.300 CR1229 (`R2-1902764`) and CR1239r1 (`R2-1908521`) alongside RAN3 CRs. The RAN3 parser omits those two files and records their paths and WG under `other_wg_cr`. The RAN2 parser reads them as RAN2 CRs with pack and release inherited from the RAN3 slot. Routing by storage slot alone would count both as RAN3 `tdocNumber` extraction failures and lose their RAN2 records. The two packs retain their RAN3 members and remain RAN3 CRPacks.

### Results

| Item | Value |
|------|-------|
| CR document inputs | 4,618 (the two RAN2-numbered files are routed to RAN2 through `other_wg_cr`) |
| Unique CRs | 3,038 |
| Duplicates removed | 1,516 |
| `tdocNumber` extraction failures | 64 (all direct TSG submissions in `tsg_direct_cr`, including 29 with `revision_of`) |
| Attachments in CR folders | 0 (`cr_folder_attachments`) |
| Documents excluded for missing CR form | 0 (`no_cr_form`) |
| Specification, CR number, or release corrected from CR sheet | 2 (1 document specification retained despite sheet disagreement, 99 CRs without a matching sheet pair) |

### Field coverage

| Field | Coverage |
|-------|----------|
| reasonForChange | 3,038/3,038 (100.0%) |
| summaryOfChange | 3,037/3,038 (100.0%) |
| consequencesIfNotApproved | 3,028/3,038 (99.7%) |
| clausesAffected | 2,971/3,038 (97.8%) |
| Cross-specification relationships | 839/3,038 (27.6%) |

### Output

`ontology/output/tsg/RAN/formal/parsed_cr/RAN3/cr_documents.json`

## Scripts

| Script | Purpose | Order |
|--------|---------|-------|
| `scripts/tsg/RAN/formal/RAN3/phase-4/cr-parser/01_parse_cover_sheets.py` | Parse cover sheets | First |
| `scripts/tsg/RAN/formal/RAN3/phase-4/cr-parser/02_parse_cr_documents.py` | Parse CR documents | Second |

## Running this step

```bash
# 1. Parse the cover sheets
python scripts/tsg/RAN/formal/RAN3/phase-4/cr-parser/01_parse_cover_sheets.py

# 2. Parse the CR documents
python scripts/tsg/RAN/formal/RAN3/phase-4/cr-parser/02_parse_cr_documents.py
```

## File locations

```
data/corpus/tsg/RAN/formal/change-requests/RAN3/derived/Rel-*/  # Inputs: DOCX CRs and cover sheets
ontology/
├── output/tsg/RAN/formal/
│   └── parsed_cr/RAN3/                        # Intermediate outputs
│       ├── cover_sheets.json
│       └── cr_documents.json
```

## Revision history

| Date | Change |
|------|--------|
| 2026-04-06 | Completed cover sheet parsing (442 → 405 CRPacks, six empty packs removed). |
| 2026-04-06 | Completed CR document parsing (2,992 → 2,966 unique CRs, 26 duplicates removed, nine failures). |
| 2026-06-12 | Reparsed after generalizing the release hierarchy: 2,992 → 2,959 unique CRs (33 duplicates removed) and 3,723 release-keyed section extensions. |
| 2026-09-23 | Recounted from outputs. Final CRPacks 405 → 438 (nine of 447 candidates had no member CRs), TSG meetings 405/405 → 428/442 (10 final packs without `tsgMeeting`), duplicates removed 26 → 33, `tdocNumber` extraction failures 9 → 18 (`cr_documents.json` metadata). |
| 2026-10-16 | Recounted after corpus reparse. Cover sheets 557 → 603, CR documents 4,291 → 4,620, unique CRs 2,956 → 3,039, duplicates removed 1,301 → 1,534, `tdocNumber` extraction failures 34 → 47, pack candidates 442 → 494, final CRPacks 433 → 465, packs missing `tsgMeeting` 5 → 13. |
| 2026-10-16 | Added TSG meeting decision-based pack selection (`tsg_cr_decision`), cover-only CR handling, skipping earlier IDs, and CR-folder attachment detection. From the rerun: unique CRs 3,039 → 3,038, duplicates removed 1,534 → 1,516, `tdocNumber` extraction failures 47 → 66 (`tsg_direct_cr` 45 → 64), pack candidates 494 → 475 (directory-only packs 30 → 11), final CRPacks 465 → 463, packs without `tsgMeeting` 13 → 0. The saved pre-run output already had these counts and matched the rerun on CR records, memberships, and the CRPack set. The output underlying the preceding row was unavailable to attribute each change. |
| 2026-10-16 | Added CR-sheet identity reconciliation (`correct_identity`) and reran. Corrected two CRs (`R3-224047` number and `R3-230977` specification), retaining one document specification despite sheet disagreement (`R3-205801`). The CR set, pack memberships, source paths, CRPack set, and memberships matched saved pre-run outputs. |
| 2026-10-17 | Added filename-based WG ownership (`cr_other_wg`) and reran. CR inputs 4,620 → 4,618 (two RAN2-numbered files in `other_wg_cr`), `tdocNumber` extraction failures 66 → 64. The sets of 3,038 CR records and 463 CRPacks were unchanged. |
| 2026-10-17 | Added exclusion of TDocs with no CR form (`split_no_form`) and reran. Zero files were removed. CR bodies matched, and metadata gained an empty `no_cr_form`. |
