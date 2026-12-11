# RAN4 Phase 4, Step 1: Parse CRs

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-4/step1_cr_parsing.md)

## Overview

Parse RAN4 change requests and their cover sheets to extract change rationales, cross-specification impact relationships, and CR pack structure.

### Save and Recover Output Files

After parsing, [Step 2](step2_neo4j_loading.md) runs `03_generate_cr_jsonld.py` to build and serialize `crpacks.jsonld`, `cr_extensions.jsonld`, `section_extensions.jsonld`, and `spec_dynamic.jsonld` before replacing them in order. If an exception or `KeyboardInterrupt` occurs while writing, it rolls back any replaced files and restores the previous four outputs. Writing the parser's JSON and loading Neo4j are separate operations.

If the process was forcibly terminated or the machine lost power, check all four files and the build state before rerunning.

The counts below come from an earlier parse. Use your run's results to confirm its actual input scope.

## Step 1-1: Parse Cover Sheets

### Input

| Source | Count | Path |
|--------|-------|------|
| Original and converted DOCX cover sheets | 2,239 | `data/corpus/tsg/RAN/formal/change-requests/RAN4/derived/Rel-*/TSG/RP-*/*_cover.docx` |
| **Total** | **2,239** (files counted separately under each release directory, representing 1,328 distinct packs) | |

> If a pack directory contains exactly one subdirectory and no other entry besides ignored `__MACOSX` or `._*` entries, `cover_dir()` descends into it to find the cover. The Rel-15 and Rel-16 directories of RP-201501 use this structure (`RP-201501/RP-201501/RP-201501_cover.docx`). Descending one level recovers their TSG meeting (RAN#89) and 12 CRs. These were the only two such pack directories under `derived` in this RAN1–5 input.

> The covers for RP-182887, RP-182899, and RP-190747 (`RP-182887 Cover.docx`, `RP-182899 Cover.docx`, and `… _Cover_draft.docx`) do not end in `_cover.docx`, so the cover parser does not treat them as pack covers. They are forms for single CRs against 38.101-2 submitted directly to TSG. They contain no CR rows with R4 numbers, so even a recognized pack could not meet the minimum of one `hasCR` relationship. Instead, Step 1-2 includes them as `tsg_direct_cr` records.

### Script

`scripts/tsg/RAN/formal/RAN4/phase-4/cr-parser/01_parse_cover_sheets.py`

### Output

`ontology/output/tsg/RAN/formal/parsed_cr/RAN4/cover_sheets.json` (7,529 KB)

### Results

| Item | Count |
|------|-------|
| Cover sheets read | 2,239 |
| Distinct CR packs by RP number | 1,331 |
| Total CR entries | 13,946 |
| TSG meeting successfully extracted | 1,328/1,331 |
| Packs without covers | 3 |

| Release | Packs | CR entries |
|---------|-------|------------|
| Rel-15 | 257 | 5,130 |
| Rel-16 | 369 | 3,817 |
| Rel-17 | 300 | 2,774 |
| Rel-18 | 253 | 1,522 |
| Rel-19 | 144 | 676 |
| Rel-20 | 8 | 27 |

### Normalize TD# Cells

A TD# cell may have a meeting name (`R4-2321075Chicago,US,November13-17,2023`), a revision marker (`revof…`), or a mistyped digit count. The earlier parser checked whether the cell **contained** `R4-\d{7}` and saved the entire cell as the number. The result did not match the CR file's tdocNumber, so the later pack link was lost. The parser now uses only the matching substring. This change corrected four cells (RP-233340, RP-233338, RP-233361, and RP-233372), leaving zero noncanonical numbers.

### Packs without Covers

RP-182836, RP-182837, and RP-190679 each contain a single CR file without a cover and account for the three missing TSG meeting assignments (1,328 of 1,331 succeeded). They went directly to a TSG meeting under RP numbers, so their files do not create regular CR records. See the notes in Step 1-2. The R4 numbers in their filenames (R4-1816555, R4-1815562, R4-1902678) are WG CRs from RP-182359 and RP-190403, and those pack files provide the CR records. These three directories contain no pack members, so no packs are generated for them in JSON-LD (Step 2).

## Step 1-2: Parse CR Documents

### Input

| Source | Count |
|--------|-------|
| Original and converted DOCX CRs (`derived` locations, including duplicates across release directories) | 31,046 |
| **Total** | **31,046** |

> Apply the Phase 4/Phase 8 cover-sheet distinction in the [shared CR input and cover-sheet rules](../../../../build/standards/extraction_policy.md#cr-parser-inputs). Six RAN4 cover files are affected in this input (`RP-182887 Cover.docx`, `RP-182899 Cover.docx`, `RP-190747 CR 0018 for 38101-2-f40_Cover_draft.docx`, `R4-1816258 Combined CR to TR 38.810 - Cover page.docx`, and `R4-2115878 BigCR Coversheet.docx` under both Rel-15 and Rel-16 of RP-211889). Of these, `RP-182887`, `RP-182899`, and `RP-190747` were submitted directly to TSG and only their covers have a form. These three `metadata.tsg_direct_cr` entries for 38.101-2 come from the covers and would disappear if excluded.

> See the [shared CR input and cover-sheet rules](../../../../build/standards/extraction_policy.md#cr-parser-inputs) for how to record unreadable documents and preserve `unconverted_doc`.

### Script

`scripts/tsg/RAN/formal/RAN4/phase-4/cr-parser/02_parse_cr_documents.py`

- The parser runs an eight-worker process pool with batches of 2,000 through `run_all` in the shared `scripts/tsg/RAN/formal/common/pool_run.py`. If a worker crashes and breaks the pool, it halves the worker count and retries unfinished items only. If the pool still fails with one worker or the item function raises, it stops without publishing partial output. Each worker runs cyclic garbage collection after each document because python-docx reference cycles otherwise retain lxml trees and increase memory use.
- On restart, the parser reloads every earlier batch JSON file (`cr_documents_batch_000` onward) and starts at the first unfinished batch. It stops if any prior batch JSON is missing.
- The resume state (`logs/tsg/RAN/formal/RAN4/phase-4/02_resume_state.json`) stores `batch_idx`, `results_count`, and `input_fingerprint`. The fingerprint covers the batch size, source of the parser and its in-repository imports, and input file paths, releases, and contents. If it changes, for example after adding a meeting, modifying a source file, or changing the batch size or parser, the parser discards the earlier batch JSON and state file and starts from the beginning. This prevents loading a removed document or missing a new one when the batch numbers now refer to different files.

### Output

`ontology/output/tsg/RAN/formal/parsed_cr/RAN4/cr_documents.json` (23.4 MiB)

### Results

| Item | Count |
|------|-------|
| CR input documents | 31,046 |
| Distinct CRs by tdocNumber | 13,952 |
| Removed duplicates | 16,882 |
| tdocNumber extraction failures | 208 (199 direct TSG submissions in `tsg_direct_cr`, plus nine other files) |
| Files in direct TSG CR directories | 4 (recorded with `wg_tdoc` in `tsg_direct_cr`) |
| Attachments excluded from CR directories | 0 |
| Excluded documents without a CR form | 0 (`no_cr_form`) |
| CRs with a Spec, CR number, or release corrected by a CR sheet | 53 (no differing Spec values kept; 819 CRs without a matching pair in the sheet) |

### Field Coverage

| Field | Coverage |
|-------|----------|
| reasonForChange | 13,945/13,952 (99.9%) |
| summaryOfChange | 13,926/13,952 (99.8%) |
| consequencesIfNotApproved | 13,920/13,952 (99.8%) |
| clausesAffected | 13,743/13,952 (98.5%) |
| Cross-specification relationships | 6,819/13,952 (48.9%) |

Before deduplication, split attachments in CR directories within a pack (`cr_attachments.split`) and files in direct TSG CR directories (`tsg_cr_decision.split_tsg_cr`). After deduplication, reconcile the Spec, CR number, and release using the CR sheet (`tsg_cr_decision.correct_identity`). The notes below describe each decision.

> If no record for a Tdoc number has a CR form, exclude the document even if it sits in a pack directory. `cr_attachments.split_no_form` records the excluded paths and Tdoc numbers in `no_cr_form`. Otherwise a record containing only the error `CR Form Table not found` would get a CR extension and a pack membership (`hasCR`), and the loader would label the Phase 1 Tdoc as `:CR`. The attachment rule only catches documents with numbers different from their directory names and would not catch this case. The RAN4 run had zero `no_cr_form` entries. Phase 8 uses the paths in that metadata to exclude such files from chunks.

> If a CR is in two pack directories, keep the entry whose pack has the higher-ranked TSG meeting outcome. `deduplicate_by_tdoc` sorts first by whether parsing produced an error, then by `tsg_cr_decision.rank`, then by path. The outcome comes from the CR sheet in the TDoc List spreadsheet from the zipped TSG RAN meeting report (`TDoc_List_Meeting_RAN#NN_*.xlsx`) for each (pack, WG document) pair. Of five RAN4 CRs appearing in multiple packs, three (R4-1816555, R4-1815562, and R4-1902678) had their duplicate under a direct TSG CR directory, so the duplicates were excluded before this check. The RAN#87e sheet marks R4-2002340 as `reissued` in RP-200401 and `approved` in RP-200484, choosing RP-200484 instead of the path-sort result RP-200401. The RAN#102 sheet marks R4-2321810 as `approved` in RP-233366 and `withdrawn` in RP-233370, choosing RP-233366. No CR had a tie in outcome rank.

> If the TSG meeting's CR sheet has no pack row and its TDoc sheet identifies the RP number as `CR`, the directory is a direct TSG submission under that RP number, not a WG CR pack. Even if a filename or form header shows an R4 number, `tsg_cr_decision.split_tsg_cr` records it as `wg_tdoc` in `tsg_direct_cr` without creating a regular CR record. RAN4 had four examples: RP-182836, RP-182837, RP-190679, and RP-243079. The first three filenames mention the WG CRs that informed the submission (R4-1816555 and R4-1815562 in RP-182359, and R4-1902678 in RP-190403). The TDoc sheet notes a wrong cover Tdoc number for RP-190679. `RP-243079.docx` is 38.101-1 CR2562 rev 2, marked `approved` at RAN#106. Its header shows `R4-2420 522`, which the sheet notes is incorrect. In Phase 1, R4-2420522 is a draftCR for 38.307. Using the WG number here would give that draftCR the form of a 38.101-1 CR and membership in RP-243079.

> A filename such as `Rev of R4-NNNNNNN` names a previous document. Do not use that number as the current Tdoc. See `_FILENAME_EARLIER` and `extract_tdoc_from_filename` in `02_parse_cr_documents.py`. For example, `R4-2511845/Rev of R4-2509437 CR on fragmented carriers TR_v2_HW_EAB.docx` under RP-252400 is for the directory's CR number R4-2511845 (38.755 CR0002, Rel-19). Reading the initial number would create a record for R4-2509437 and leave R4-2511845 as a member supported only by a cover entry without a matching CR file.

> Reconcile the CR's Spec, CR number, and release against the (pack, WG document) row of the TSG meeting CR sheet (`tsg_cr_decision.correct_identity`). The filename, form header, and form's `Release:` cell do not always agree. Use the sheet for CR number and release. For Spec, if the filename and header agree, keep the document's value even when it differs from the sheet. The metadata stores the parsed and sheet values in `registry_identity_corrections`, any conflicting Spec values retained in `registry_identity_kept_spec`, and the number of unlisted pairs whose document values were retained in `registry_identity_unlisted`. The RAN4 parser reads the CR number from the CR cell (`cr_form.form_fields`), so an empty cell stays blank until backed by the sheet. The sheet filled 22 empty CR numbers (e.g., R4-2115456, 2203) and changed 18 already populated values (e.g., R4-1915775, 0389 to 0396). It changed 11 releases: four Rel-18 to Rel-17, three Rel-17 to Rel-18, two Rel-18 to Rel-19, one Rel-18 to Rel-16, and one Rel-15 to Rel-17. Four Spec corrections were applied when the filename and header did not agree: R4-2002340 (38.113 to 38.133), R4-2100533 (37.015 to 37.105), R4-2204173 (38.101-1 to 38.101-3 and CR 1004 to 0703A; filename `38101-1_CR1004_(Rel-17)_R4-2204173_Big CR for 38.101-3…`), and R4-2214627 (36.133 to 38.133 and CR 7174 to 2586). `registry_identity_kept_spec` was empty.

### Choose the CR Form Table

A form table has at least two field-label cells. Match labels by prefix. If tracked changes removed a label cell, use the field's position in the form (`scripts/tsg/RAN/formal/common/cr_form.py`). That is how the parser reads the deleted `Summary of change` labels in R4-1907863, R4-2507604, and R4-2507605. If an empty paragraph separates two tables in a form, `cr_form.form_block` treats the form table and the adjacent table as one block if no nonempty paragraph intervenes.

The ten-row minimum counts only tables in that block with body-field labels (`find_cr_form_table`). Tables with only metadata (Title, Source, Release, Date, and similar fields) do not count. When the leading table contains only metadata and the remaining form body has fewer than ten rows (for example, a 14-row form split 5+9 or a Date-bearing form split 6+8), the parser reports `CR Form Table not found` and does not support that layout.

**WG input check**: None of this WG's 31,046 inputs used that layout, including 220 reopened with a higher address-space limit. Although the metadata helper `cr_form.form_fields` does not impose a row minimum, Phase 4 calls it only after identifying the form table. That helper therefore cannot recover metadata in the unsupported layout.

**Difference between phases**: The RAN5 Phase 8 chunk parser (`_form_table` in `01_parse_cr_chunks.py`) uses the first table with form field labels and no row floor. It reads the four body fields and the title and category from `form_fields`, so it can read those layouts. The test at `scripts/tsg/RAN/formal/common/phase-4/test_cr_form_split_boundary.py` checks which layouts all five WG parsers accept and reject.

### Recover Empty Values by Field Position

If reading a field by its label (`cr_form.labelled_value`) yields an empty result, infer the field's value range from its position using `form_value` in `scripts/tsg/RAN/formal/common/cr_form_slot.py`. The range starts at the field label and ends at the next field label in the template. It supplies a value only when exactly one row has text and that row has no instructional text.

**Examples**: The fallback applies to a form that deletes the last `Clauses affected` label, labels with typographical errors (`lauses affected:` and `Summfary of change:`), and forms with an empty label row followed immediately by the value. If the current label exists but the next label in the template is missing, the parser leaves the range unresolved because it could contain the next field's value. For example, R4-2108478 removed the `Clauses affected` label and put its value below the `Consequences if not approved` row. The positional fallback fills empty values only.

**Values recovered for this WG**: Four fields were filled: `summaryOfChange` in R4-2008868 (the value on the following row), `clausesAffected` in R4-2012242 and R4-2012232 (damaged labels), and `clausesAffected` in R4-2108478 (deleted final label).

> During conversion LibreOffice recomputes the `DOCPROPERTY` field results in the cover Title and Work item code cells from document properties. A stale template value can then fill a result that Word left empty in the original. If the original DOC with the same name is available, `form_title` in `scripts/tsg/RAN/formal/common/cr_word_title.py` corrects the converted title from the original Title cell. For the Work Item, `form_work_item` does so only when the original field result is empty or contains nested fields. The conversion can drop characters following the inner field in the outer field's result, as with RAN5 `R5-205899`: `TEI14_Test, LTE_V2X-UEConTest` loses its final character. The conditional fallback accounts for text retained in the DOC even if tracked changes mark it deleted, as with `NR_HST-coreCore` in RAN4 `R4-2108257`. The correction changed one title and zero Work Items for this WG. The nested fields in `R4-1905487` had left only the first two words of the title.

> Identify the CR's owner WG from the first WG number in the filename, not the directory slot (`collect` in `scripts/tsg/RAN/formal/common/cr_other_wg.py`). Files with a different first WG number are excluded from the RAN4 CR list, logged with their path and owner in `other_wg_cr`, and read by that WG's parser. A CR with an R4 number in another WG's slot still belongs to RAN4, with the pack and release taken from the slot. `01_parse_cover_sheets.py` reads the pack's cover as a `foreign_packs` entry. The check found no foreign CRs in RAN4 slots and no RAN4 CRs in foreign slots. Rerunning with the rule changed only the addition of the `other_wg_cr` metadata.

### RAN4-Specific Details

- Seven digits in the **R4-\d{7}** pattern.
- Spec numbers may include suffixes as in 38.101-1 and 38.101-3.
- The 208 tdocNumber failures comprise 199 direct TSG CRs, which use their own RP numbers and are recorded in `tsg_direct_cr` instead of becoming WG CRs, and nine other files: six draft 38.133 annexes or company CR files and three direct TSG CR bodies whose forms are on their covers (RP-182887, RP-182899, and RP-190747).
