# RAN5 Phase 4, Step 1: Parse CRs

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-4/step1_cr_parsing.md)

## Overview

Parse RAN5 change requests to extract the reason for change, summary, consequences if not approved, affected clauses, cross-specification impacts, and CR pack summaries.

In RAN5, the cover sheet and CR body share a single DOCX, so no separate cover-sheet parser is needed. The combined parser `01_parse_cr_documents.py` reads file paths, document headers, CR form tables, and pack covers, then checks identifiers against the CR sheet.

### Save and Recover Output Files

The parser computes and serializes `cr_documents.json`, `crpacks.json`, and `parse_summary.json` before replacing them in order. If an exception or `KeyboardInterrupt` occurs during a write, it restores the replaced files. The parser clears resume state and batch JSON only after the final writes succeed. Rerunning with the same input can therefore reuse completed batches.

If the process was forcibly terminated or the power failed, check all three outputs and resume state before rerunning. Saving the parser outputs is separate from loading Neo4j.

## Input

### Paths

| Source | Path | Purpose |
|--------|------|---------|
| CR document slots | `data/corpus/tsg/RAN/formal/change-requests/RAN5/derived/Rel-*/TSG/RP-*/**/*.docx` | RP pack documents extracted and converted by Phase 0. Read each legacy DOC via the converted DOCX in the same location. |

The `collect` function in shared `scripts/tsg/RAN/formal/common/cr_inputs.py` defines the input rules for the Phase 4 and Phase 8 parsers. It looks in pack subdirectories, skips a DOC whose converted DOCX is already collected, and reports an unconverted DOC separately.

### File Counts from the Recorded Run

| Source | File count |
|--------|------------|
| DOCX files in input slots (including 11,193 conversions from DOC) | 42,691 |
| Pack covers matching `*_cover.docx` (excluded) | 1,790 |
| Smaller text version of a distributed `X.docx` and same-directory conversion `X.doc.docx` (excluded by `docx_pick.drop_shipped_twins`): the distributed DOCX for R5-252974 `38.533 12.4.1.1 TT` appeared under both Rel-18 and Rel-19 | 2 |
| Unreadable documents (17 unconverted DOC files and four DOCX files that were not ZIP archives; `unconverted_doc` metadata), recorded as open failures | 21 |
| **Files collected by the parser** | **40,920** |

`collect_cr_documents()` filters only pack covers out of the list built by `cr_inputs.collect`. Using the `_cover.docx` suffix avoids excluding CRs with “Coverage” in the name. Pack covers are not CRs, so the parser excludes them during collection and uses them only to populate `CRPack.tsgMeeting`.

## Stages

| Stage | Purpose | Status |
|-------|---------|--------|
| 1-1 | Collect files (`cr_inputs.collect` and exclude pack covers). | Implemented |
| 1-2 | Parse filename identifiers (`tdocNumber`, `specNumber`, and `crNumber`). | Implemented |
| 1-3 | Read `crPackId` from the RP directory name. | Implemented |
| 1-4 | `find_cr_form_table()` locates a table with at least two form labels (`cr_form.is_form_table`). The ten-row minimum applies to one body of form content and includes rows from tables in `cr_form.form_block` that have labels, even if an empty paragraph splits the form. | Implemented |
| 1-5 | `cr_form.labelled_value()` extracts four fields by label. | Implemented |
| 1-6 | `extract_other_specs()` extracts Core, Test, and O&M impacts. | Implemented |
| 1-7 | Deduplicate by `tdocNumber`, preferring error-free records, packs with higher-ranked TSG meeting decisions, packs whose covers list the Tdoc, then the first by path. | Implemented |
| 1-8 | Summarize CR packs (`tdocNumbers` and `releases`). | Implemented |
| 1-9 | Process batches of 2,000 with an eight-worker pool (shared `pool_run`) and resume support. | Implemented |
| 1-10 | Write JSON. | Implemented |

## Stage 1-1: Collect Input Files

```
data/corpus/tsg/RAN/formal/change-requests/RAN5/derived/Rel-15/TSG/RP-XXXXXX/**/*.docx
```

Apply these rules.

- Collect DOCX files case-insensitively, including in subdirectories of each pack.
- Skip DOC files with a collected conversion. Record unconverted DOC files in `unconverted_doc`.
- Exclude pack covers matching `*_cover.docx`.

A directory such as `Rel-15` reflects the RP pack's classification at download time. One RP pack can contain CRs for multiple releases. Stage 1-5 reads a CR's actual release from the form's `Release` field. If the TSG meeting CR sheet lists a release for that CR, Stage 1-7 reconciles it to the sheet value.

> See the [shared CR input and cover-sheet rules](../../../../build/standards/extraction_policy.md#cr-parser-inputs) for the Phase 4/Phase 8 cover-sheet distinction.

> Use the [shared CR input and cover-sheet rules](../../../../build/standards/extraction_policy.md#cr-parser-inputs) to record unreadable documents and preserve `unconverted_doc`.

## Stage 1-2: Parse Filenames

Example filename: `38508-1_CR3115_(Rel-18)_R5-242321_description.docx`

| Field | Regular expression | Example value |
|-------|--------------------|---------------|
| `tdocNumber` | `R5-\d{6}` | `R5-242321` |
| `specNumber` | `^(\d{2})(\d{3})(-\d+)?_` | `38.508-1` |
| `crNumber` | `_CR(\d+(?:r\d+)?)` | `3115` (`3115r1` with revision) |

If the filename contains no R5 number, `extract_tdoc_from_document()` looks for the document's submission number in the first eight paragraphs. It checks the 3GPP/TSG header first. If the document has a CR form table, it also checks paragraphs before the change description. It preserves `R5s` and normalizes `R5_` to `R5-`. Numbers cited in CR form cells do not qualify for this fallback. The metadata records failed paths and counts.

The run recorded **1,839 extraction failures**: 1,828 non-CR supporting documents in packs, such as discussion, TP analysis, and status reports, and 11 direct TSG submissions with a CR form (Stage 1-7). Separately, one document in a direct TSG CR directory (RP-193059) has a WG number but is recorded under `tsg_direct_cr` rather than as a CR. See Stage 1-7.

> If the filename has no CR number, fill it from the CR and rev fields in the form header (`form_fields`). Files such as `R5-183717_NB_IOT_36.903_6.2.18.docx` omit the number, and if every copy uses that naming pattern, this fallback is what supplies `crNumber` for Phase 8 chunks. The filename comes first because the form can be wrong (`R5-197579` has CR0111r1 in the filename but `01110267` in the form). Append `r{revision}` only for a numeric, nonzero rev field. If it is empty, use the number alone and fill the revision from the CR sheet (Stage 1-7). Of 2,243 RAN5 records without a CR number in the filename, 2,240 obtained one from the form. The other three (R5-206769, R5-206857, and R5-206858, CRs updating the 38.905 TP analysis) also omit it in the form, so the CR sheet supplies it. No CR record lacks a number.

## Stage 1-3: Read the Pack ID from the RP Directory

Use the pack directory immediately under `Rel-*/TSG/` as `crPackId` (for example, `RP-181570`). CRs in its subdirectories receive the same ID. All CRs under the same RP directory belong to that pack.

```python
cr_pack_id = cr_inputs.pack_id(cr_path, INPUT_DIR)  # RP-NNNNNN
```

The run found **1,430 distinct RP numbers** and stored them as CRPack nodes.

## Stage 1-4: Find the CR Form Table

The CR form table does not have a fixed index. Find the first table that satisfies both conditions below.

```python
def _has_form_label(table) -> bool:
    return any(
        cr_form.is_label(c.strip(), label)
        for cells in docx_text.table_rows(table)
        for c in cells[:2]
        for label in cr_form.FORM_LABELS
    )


def find_cr_form_table(doc: Document):
    for table in cr_form.form_tables(doc):
        if not cr_form.is_form_table(table):
            continue
        body = [
            t for t in cr_form.form_block(table)
            if t is table or _has_form_label(t)
        ]
        if sum(len(t.rows) for t in body) >= 10:
            return table
    return None
```

Conditions:

1. At least ten rows.
2. At least two form-label cells (e.g., `Reason for change`, `Summary of change`, `Consequences if not approved`, and `Clauses affected`).

`cr_form.form_tables` also returns forms nested in an outer table cell. It normalizes label text with NFKC and checks prefixes, including known variants such as `Reason history for change:` in R5-198186 and `Consequences if not- approved:` in R5-205943. If no table meets the two conditions, it reports `CR Form Table not found`. The ten-row minimum counts the tables in the form block that have body labels (`find_cr_form_table`) and excludes metadata-only tables (Title, Source, Release, Date, and similar fields). If the metadata table comes first and the labeled body has fewer than ten rows, such as a 14-row form split 5+9 or a Date-bearing form split 6+8, the layout is unsupported and returns that error. None of the 40,899 documents opened from 40,920 inputs used this layout. The parser reported open failures for the remaining 21 (17 unconverted DOC and four IRM-encrypted files). `cr_form.form_fields` has no row minimum of its own but Phase 4 calls it only after a form table is found. The Phase 8 RAN5 chunk parser (`_form_table` in `01_parse_cr_chunks.py`) selects the first table with form labels and no minimum. It reads the four body fields and the title and category from `form_fields`, including for this layout. The acceptance rules for all five WG parsers are covered by `scripts/tsg/RAN/formal/common/phase-4/test_cr_form_split_boundary.py`.

## Stage 1-5: Extract Four Body Fields

`cr_form.labelled_value(table, label)` looks in three places, in this order.

1. The first non-label value on the matching row.
2. The expected field position in the form template if tracked changes removed the label and left the value.
3. Label cells in the form table and in adjacent tables with no nonempty paragraph between them (`cr_form.form_block`) when the form spans tables. For example, the first table in R5s190918 ends after `Reason for change`.

> If label lookup (`cr_form.labelled_value`) yields no value, fall back to the field position using `form_value` in `scripts/tsg/RAN/formal/common/cr_form_slot.py`. Accept a value between this and the next template label only when exactly one row contains text and it is not an instruction. This handles a deleted last `Clauses affected` label, damaged labels such as `lauses affected:` and `Summfary of change:`, and an empty label row with the value immediately below. If the next label is missing, leave the range unresolved so it does not capture the next field's value. For example, R4-2108478 placed the value for the deleted `Clauses affected` label below `Consequences if not approved`. This method fills empty fields, preserving any value found by label. In RAN5 it filled only `consequencesIfNotApproved` in R5s220398, whose empty label row was followed by an unlabeled cell containing only `8.`.

> LibreOffice recomputes the Title and Work item code `DOCPROPERTY` results from document properties. It can insert stale template content in a field result Word left empty. When the original DOC shares the converted file's name, `form_title` in `scripts/tsg/RAN/formal/common/cr_word_title.py` corrects the title from the original Title cell. `form_work_item` applies a fallback only if the original Work Item field has an empty result or nested fields. In the nested case the conversion can lose the part of the outer field's value after the inner field, as in R5-205899 where `TEI14_Test, LTE_V2X-UEConTest` loses its final character. The fallback is conditional because the DOC body may retain deleted text under tracked changes, such as `NR_HST-coreCore` in RAN4 R4-2108257. This process corrected 73 titles and 29 Work Items for RAN5. For R5-195322, it removed the text for test case 7.9A.1 that had been appended to the original title. For R5-192002, it reduced `5GS_NR_LTE-UEConTest 5GS_NR_LTE-UEConTest` to `5GS_NR_LTE-UEConTest`.

Read the form table itself first. A nearby change-description table, such as a TTCN change table, may use the same `Reason for change` label. `extract_other_specs()` reads rows in the same table block.

The table below lists the four body fields. Identifiers, Release, Title, and Work Item are built separately during extraction and reconciliation.

| Stored field | Label (case-insensitive) |
|--------------|--------------------------|
| `reason_for_change` | `reason for change` |
| `summary_of_change` | `summary of change` |
| `consequences_if_not_approved` | `consequences if not approved` |
| `clauses_affected` | `clauses affected` |

The above steps and the parser's `CRDocumentData` definition govern Title, Work Item, Release, and CR identifiers. Distinguish Phase 1 metadata such as Source and Category from these four body fields. The TSG meeting number comes from the pack cover, not the CR form (Stage 1-8).

## Stage 1-6: Extract Three Cross-Specification Impact Types

`extract_other_specs()` locates the first CR form row with “Other specs” or “Other core” and extracts specification numbers from that row and up to four following rows.

Shared `cr_form.text_specs` recognizes part numbers such as `36.521-5` and checks them against existing Phase 0 TS and TR `source/` slots. Prefer an exact number. If absent, use the suffix without leading zeros only if that variant exists (`38.101-01` becomes `38.101-1`, whereas `38.817-01` stays unchanged). If the apparent suffix is followed by more digits or a period with three digits, do not interpret it as a part suffix. For example, `38.213-38.214` contains two specification numbers.

Sort the targets into three lists based on the row text.

| Field | Condition |
|-------|-----------|
| `affects_core_spec` | Row contains “core” |
| `affects_test_spec` | Row contains “test” |
| `affects_om_spec` | Row contains “o&m” or “o & m” |

**5,638 of 29,438 CRs (19.2%)** had a cross-specification impact in the recorded run.

| Relationship | Recorded Neo4j count |
|--------------|----------------------|
| Total individual `affects_core_spec` values | — |
| `AFFECTS_CORE_SPEC` (Spec hubs only) | 88 |
| `AFFECTS_TEST_SPEC` (Spec hubs only) | 6,292 |
| `AFFECTS_OM_SPEC` | 1 |

Most cross-specification impacts target Test Specs because RAN5 handles conformance testing. Core and O&M impacts are uncommon in this input.

## Stage 1-7: Deduplicate by tdocNumber

Keep one record per `tdocNumber` when a CR reappears in another pack or release directory. Prefer a record that parsed without errors, then the highest-ranked TSG outcome, then a record named in its pack cover, and finally the first by path. Sorting only by path can prioritize an unreadable or formless copy over a usable result or choose an unapproved pack.

```python
def deduplicate_by_tdoc(results, listed=frozenset()):
    seen = {}
    for r in sorted(results, key=lambda r: (bool(r.errors), tsg_cr_decision.rank(r.tdoc_number, r.cr_pack_id),
                                            (r.cr_pack_id, r.tdoc_number) not in listed, r.source_path)):
        if r.tdoc_number and r.tdoc_number not in seen:
            seen[r.tdoc_number] = r
    return sorted(seen.values(), key=lambda r: r.source_path)
```

Before deduplication, split attachments under a CR directory (`cr_attachments.split`) and documents submitted directly to TSG (`tsg_cr_decision.split_tsg_cr`). After deduplication, reconcile Spec, CR number, and release against the CR sheet (`tsg_cr_decision.correct_identity`).

The recorded run collected 40,920 files and produced 29,438 distinct CRs after removing 9,614 duplicate entries and excluding 1,839 with no tdocNumber, 27 CR-directory attachments, one direct TSG submission directory document, and one file with no CR form. Of the 1,839 extraction failures, 1,828 were pack attachments without a CR form (e.g., TP analysis and discussion), and 11 had forms but were submissions directly to TSG. The 11 lacked a WG document number, so the parser records them under `tsg_direct_cr` rather than building CR identities for them.

> If a CR appears in more than one pack, choose the top-ranked TSG outcome (`scripts/tsg/RAN/formal/common/tsg_cr_decision.py`). Read each (pack, WG document) pair in the CR sheet of the meeting's TDoc List spreadsheet inside the TSG RAN report ZIP (`TDoc_List_Meeting_RAN#NN_*.xlsx`). Excluding attachments, RAN5 had 42 CRs in multiple packs. Ranking by decision and sorting by path chose the same packs as the final dataset. No rank ties required the `cover_listed` check. Forty of the 42 were RAN#100 CRs found under RP-230977 or RP-230978 and also under RP-230979. Only RP-230977 and RP-230978 were `approved`. The RP-230979 cover lists CRs of both packs, so the cover alone would not determine selection. For R5-237749 the RAN#102 sheet lists RP-232813 as `approved` and RP-232814 as `withdrawn`. The final case, R5-197218, is from a direct TSG CR directory as explained below.

> If the TSG CR sheet has no pack row and its TDoc sheet lists the RP number as `CR`, the `Rel-*/TSG/RP-NNNNNN/` directory represents a direct TSG submission under that RP number. Even if an enclosed filename uses a WG number, `tsg_cr_decision.split_tsg_cr` records it under `tsg_direct_cr` as `wg_tdoc` rather than a CR record. Otherwise the WG CR could be assigned to a nonexistent pack or create a spurious CRPack. RAN5 had one such case, RP-193059 (RAN#86, 38.523-1), whose `wg_tdoc` is R5-197218. R5-197218 remains CR0887 from RP-191692 (`approved` at RAN#85), and RP-193059 does not become a CRPack.

> If a pack's CR directory (`RP-NNNNNN/R5-NNNNNN/`) contains a file with another number and the CR matching the directory number already has its own record, treat the other file as an attachment. `scripts/tsg/RAN/formal/common/cr_attachments.py` stores excluded paths in `cr_folder_attachments`. Of 27 excluded RAN5 paths, ten had previously supplied CR records. Their ten Tdocs appeared only as attachment copies, so their CR records disappeared. Nine (R5-181524, R5-181525, R5-181830, R5-181832, R5-187284, R5-190859, R5-192025, R5-192448, and R5-193288) were TP analysis or discussion documents in other CR directories and appeared as `CR Form Table not found` records under the IDs from filenames or document headers. R5-221179 occurs in the R5-221779 directory under RP-220086. Phase 1 links R5-221179 to R5-221779 by `REVISED_TO`, and the RAN#95e sheet approves R5-221779 without listing R5-221179 under RP-220086. Remaining excluded paths were copies of the same attachment in another release or of CRs already recorded elsewhere. For example, `RP-200065/R5-201241/R5-201240.docx` is excluded because the RAN#87e sheet approved R5-201240 under RP-200066 and the record uses that copy.

> Exclude a document if no records for its Tdoc number contain a CR form, even when it appears in a pack directory. `cr_attachments.split_no_form` records its path and Tdoc number in `no_cr_form`. Leaving it would give an otherwise empty `CR Form Table not found` record an extension and a pack membership (`hasCR`) and mark the Phase 1 Tdoc as `:CR`. The attachment rule above only handles numbers mismatching the directory and does not cover this case. RAN5 had one such file, `R5-244000` (R5-244000 under RP-240954, 38.903 Rel-18 PRD), whose XML contains neither `Reason for change` nor `CHANGE REQUEST`. The Phase 1 type `CR` preserves its label without creating an extension or pack membership. Phase 8 uses the same metadata path to exclude it from chunking.

> Compare each (pack, WG document) pair with the TSG meeting CR sheet using `tsg_cr_decision.correct_identity(unique_results)`. As with RAN1–4, RAN5 uses a numeric `cr_number` and stores the revision separately as `rev`. `correct_identity` strips revision suffixes to compare only the number. Then `correct_revision` applies the sheet's revision to corrected numbers, or a nonzero sheet revision when the number already matches and the document lacks a revision. It preserves an existing revision. Use the sheet for CR number and release because the filename, form header, and `Release:` cell may disagree. If the filename and form header agree on a Spec, retain it even if the sheet differs. Metadata records [parsed value, sheet value] by field in `registry_identity_corrections` (including a `rev` field), retained Spec values in `registry_identity_kept_spec`, and the count of unmatched pairs in `registry_identity_unlisted`. Reprocessing the same input with the current parser changes 78 CRs: four CR numbers, 12 revisions, and 65 releases, with overlap. Nine records only received revision 1 from the sheet (R5-192401, R5-192504, R5-204726, R5-225616, R5-231611, R5-235932, R5-237956, R5-247884, and R5-255395). Their filenames, such as `CR0626`, omit a revision or their form rev cell is empty, while the sheet and Phase 1 list show revision 1. Keep a revision explicitly printed in a document even when the sheet disagrees. Three of the four CR-number corrections (R5-206769, R5-206857, and R5-206858) filled numbers and revisions absent from both filename and header (Stage 1-2). R5-197237 has the only changed number that was present in the file. The filename says CR1292, which belongs to R5-196833, and the sheet says 1293. The release corrections include 25 from Rel-16 to Rel-17, 11 from Rel-15 to Rel-16, eight from Rel-15 to Rel-17, and five from Rel-18 to Rel-19. No Spec changed, `registry_identity_kept_spec` is empty, and 5,074 CR pairs are absent from the sheet. The earlier canonical output `parsed_cr/RAN5/cr_documents.json` predates separating numbers and revisions and still appends the revision to `cr_number`. Its metadata counts the nine revision-only changes as number changes, reporting 13 CR numbers and 65 releases corrected.

## Stage 1-8: Summarize CR Packs

```python
def build_crpacks(results):
    packs = defaultdict(lambda: {"tdoc_numbers": [], "release_set": set()})
    for r in results:
        packs[r.cr_pack_id]["tdoc_numbers"].append(r.tdoc_number)
        packs[r.cr_pack_id]["release_set"].add(r.release)
    ...
```

Each CR pack contains `crPackId`, a sorted `tdocNumbers` list, the `releases` represented by each CR after deduplication and identity reconciliation, `crCount`, and `tsgMeeting`. Extract `tsgMeeting` from the first five paragraphs of the cover (`RP-NNNNNN_cover.docx`) using `(TSG[- ]?)?RAN\s*(Meeting\s*)?#(\d+)`, and normalize it to `RAN#NNN`. Check all copies when the pack appears in multiple release directories. Use null if no cover can be read and record a conflict if copies identify different meetings. Do not infer a replacement value. The counts for populated values, missing covers, unreadable covers, and conflicts are in `metadata.tsg_meeting` in `crpacks.json`.

The earlier run recorded **1,430 CR packs**, all with a TSG meeting from RAN#78 through RAN#112 (35 meetings), and zero missing covers, read failures, or conflicts.

## Stage 1-9: Parallel Parsing and Resume

Process inputs in batches and limit concurrent workers to available memory. The 40,920 inputs and 21 batches below are from an earlier run.

- **Process pool**: Use `run_all` in shared `scripts/tsg/RAN/formal/common/pool_run.py` with a default cap of `MAX_WORKERS = 8`. A positive `SPECTRA_PARSE_WORKERS` caps concurrency at the smaller of its value and the default. On memory-constrained PCs, set `export SPECTRA_PARSE_WORKERS=1`. If a worker dies and breaks the pool, for example due to an out-of-memory kill, halve the worker count and retry only unfinished inputs. If the pool still fails with one worker or an item function raises, stop without publishing partial results. Each worker runs cyclic garbage collection after each document because python-docx object cycles retain lxml trees.
- **Batch size**: `BATCH_SIZE = 2000` (21 batches in the recorded run).
- **Partial results per batch**: `ontology/output/tsg/RAN/formal/parsed_cr/RAN5/cr_documents_batch_{idx:03d}.json`.
- **Resume state**: `logs/tsg/RAN/formal/RAN5/phase-4/01_resume_state.json` holds `{batch_idx, results_count, input_fingerprint}`. The fingerprint covers the batch size, source of the parser and its in-repository imports, the specification-number set used to check references, and input paths, releases, and contents.
- **Restart**: When the stored and current input fingerprints match, `start_batch` begins after the last completed batch. If inputs or parser code changed, for example after adding a meeting or changing the batch size, discard the previous batch JSON and resume file and start over. Otherwise changed batch numbering could retain removed documents or skip new ones. Load all earlier `cr_documents_batch_000` and subsequent files before processing pending batches. If any required prior batch JSON is missing, stop instead of producing incomplete output.
- **Successful completion**: `cleanup_partial_files()` removes all batch JSON files and the resume file.

## Stage 1-10: Write JSON Outputs

| File | Recorded size | Contents |
|------|---------------|----------|
| `cr_documents.json` | 31,387,301 bytes | `{metadata, documents: [...]}`, 29,438 distinct CRs. The stored schema description names 15 fields: tdoc_number, cr_pack_id, release, spec_number, cr_number, reason_for_change, summary_of_change, consequences_if_not_approved, clauses_affected, affects_core_spec, affects_test_spec, affects_om_spec, rejected_spec_refs, source_path, and errors. Metadata also includes `tsg_direct_cr`, `tdoc_extraction_failed_paths`, `unconverted_doc`, `cr_folder_attachments`, `no_cr_form`, `other_wg_cr`, `registry_identity_corrections`, `registry_cover_number_corrections`, `registry_identity_kept_spec`, `registry_identity_unlisted`, `strict_namespace_opened`, and `rejected_spec_refs`. |
| `crpacks.json` | 871,911 bytes | `{metadata, packs: [...]}`, 1,430 CR packs with crPackId, tsgMeeting, tdocNumbers, releases, and crCount. Metadata tracks tsg_meeting coverage. |
| `parse_summary.json` | 1,318 bytes | total_files_found, unique_crs, duplicates_removed, tdoc_extraction_failed, field_coverage, and per-release release_stats (total, with_reason, with_summary, and errors). |

The current `CRDocumentData` adds `rev`, `title`, `category`, `work_item`, `tsg_number`, and `tsg_revision_of` to the 15 earlier fields. The sizes and counts above are historical measurements, not file size estimates for the current schema.

## Recorded Parsing Results

| Metric | Value |
|--------|-------|
| total_files_found | 40,920 |
| unique_crs | 29,438 |
| duplicates_removed | 9,614 |
| tdoc_extraction_failed | 1,839 |
| errors_count | 18 |
| crpacks_count | 1,430 |

### Field Coverage (29,438 Distinct CRs)

| Field | Extracted | Coverage |
|-------|-----------|----------|
| reasonForChange | 29,420 | 99.94% |
| summaryOfChange | 29,416 | 99.93% |
| consequencesIfNotApproved | 29,408 | 99.90% |
| clausesAffected | 29,379 | 99.80% |
| At least one Core/Test/O&M impact | 5,638 | 19.15% |

### Release Distribution and Precedence

`release_stats` in `parse_summary.json` counts from the CR objects' `release` field. The parser first uses filename tokens, then the form's `Release:` field, and then the input directory name, which prevents attributing mirrored documents to the wrong release. After deduplication, the TSG CR sheet takes priority for pairs it lists (Stage 1-7). The release of `37571-3_CR0127_(Rel-10)_R5-201624.docx`, for example, is Rel-16 according to the sheet.

| Release | Distinct CRs | with_reason | with_summary | Errors |
|---------|--------------|-------------|--------------|--------|
| Rel-13 | 18 | 18 | 18 | 0 |
| Rel-14 | 297 | 297 | 297 | 0 |
| Rel-15 | 3,869 | 3,869 | 3,869 | 0 |
| Rel-16 | 7,991 | 7,977 | 7,976 | 14 |
| Rel-17 | 8,488 | 8,488 | 8,486 | 0 |
| Rel-18 | 6,124 | 6,120 | 6,120 | 4 |
| Rel-19 | 2,651 | 2,651 | 2,650 | 0 |
| **Total** | **29,438** | **29,420** | **29,416** | **18** |

> The chosen release can differ from the directory name. For distribution by input directory, count `source_path` instead.

## Error Analysis (18 Records)

`CRDocumentData.errors` stores a list of error strings. The earlier run found two causes.

- **DOCX open failed because a Word 97–2003 DOC has no converted copy**: 14 records (R5-198526, R5-199329, R5-200757, R5-200972, R5-201069, R5-201238, R5-201772, R5-202714, R5-202821, R5-202822, R5-202887, R5-204823, R5-204826, and R5-206750, all TS 38.521-1 CRs). Seventeen unconverted DOC files were copies of 14 Tdocs across releases. Each retained the filename's Tdoc, Spec, CR number, and release, keeping it in the pack's CR list and `crCount`.
- **DOCX open failed because an OLE container holds IRM-encrypted OOXML**: four records (R5-241785 through R5-241788). Rights-managed content requires a license to open.

R5-244000 showed `CR Form Table not found` and was excluded under `no_cr_form` because it lacked the CR form. Nine other files with the same error were attachments in other CR directories and did not become CR records (Stage 1-7).

## Script

| Script | Purpose |
|--------|---------|
| `scripts/tsg/RAN/formal/RAN5/phase-4/cr-parser/01_parse_cr_documents.py` | Combined parser: collect inputs, parse filenames and tables, resolve cross-specification references, summarize CR packs, resume batches, and write JSON. |

## Run the Parser

```bash
python3 scripts/tsg/RAN/formal/RAN5/phase-4/cr-parser/01_parse_cr_documents.py
```

- Log: `logs/tsg/RAN/formal/RAN5/phase-4/01_parse_cr_documents.log`
- Resume state: `logs/tsg/RAN/formal/RAN5/phase-4/01_resume_state.json`
- After interruption, restart after the last completed batch if inputs, batch size, and parser are unchanged. Otherwise the runner starts from the beginning.

## Related Documents

- [Phase 4 Overview](README.md)
- [Step 2: Load into Neo4j](step2_neo4j_loading.md)
- [Step 3: Validate the CQs](step3_validation.md)
- [Phase 4 Design Specification](design-spec/tdoc_ontology_specs(CR).md)
