# Extracting document text and auxiliary elements

**English** · [한국어](../../../../tsg/build/standards/extraction_policy.md)

This standard covers extracting text, tables, figures, and equations from official RAN1–RAN5 documents and storing the results in the knowledge graph and vector database. The document type and working-group (WG) parser determine what is processed. Use the [chunking standard](chunking_standards.md) and the specific stage's checks to verify completion.

The [component guide](../../../common/process/internal_components.md#document-assets) explains when to extract tables, figures, and equations in advance and when to open the original document for a question. See the [email guide](../../RAN/email/README.md) for the coverage of email bodies and attachments.

## 1. What to preserve and exclude

### 1.1 Preserve (PRESERVE)

When the following material occurs in the selected input, preserve it according to the corresponding WG and phase extraction contract. See §3.2 for the WG matrix for auxiliary collections.

| Category | Location | Destination collection | Purpose |
|---|---|---|---|
| **A. ASN.1 IE SEQUENCE/CHOICE definitions** | `IE_NAME ::= SEQUENCE { ... }` | `ran{N}_ts_asn1_chunks` (RAN2/3) | Retrieve IE structure |
| **B. ASN.1 IE field description tables** | `<IE_NAME> field descriptions <field_1> <description>...` | `ran{N}_ts_ie_descriptions` (RAN2/5) | Retrieve IE semantics |
| **C. Individual capability rows** | 38.306 table rows (`feature Indicates whether...`) | `ran{N}_ts_capabilities` (RAN2) | Match a specific feature row |
| **D. Test case text** | RAN5 38.521-x, 38.523-x — Test purpose / Procedure | Included in the `ran5_ts_sections` text | Retrieve test cases |

For current RP-WID text coverage, see the [collection scope guide](data_collection_scope.md). The option in use at the time is preserved in §4 below.

### 1.2 Exclude (EXCLUDE)

Record the retention or exclusion rule for the following elements in the applicable design spec, and compare the output with the original document.

| Category | Rationale | Where to document it |
|---|---|---|
| Foreword | Boilerplate guidance common to specifications | `docs/tsg/RAN/formal/RAN{N}/phase-7/design-spec/` |
| Change History table | Version history adds noise to text searches | Same location |
| References section (Section 2) | List of references | Same location |
| Void section | No body text | Same location |
| Container section | Has subsections but no body text of its own | Same location |
| Binary image or figure | Text-search chunks contain the caption and surrounding text. View the figure itself in the original document or an extracted file. | The parser and the [guide to tables, figures, and equations](../../../common/process/internal_components.md#document-assets) |
| OMML XML or binary equation object | Chunks preserve the linear equation notation read by `docx_text.chunk_text` and the surrounding text. Check the DOCX or extracted asset for the original rendering. | Shared `docx_text.py` and the parser |

### 1.3 Material stored in dedicated collections

Store the following material outside the general-purpose `ts_sections` collection. See §3.2 for the WGs that use each collection.

| Category | Previous handling | Current handling |
|---|---|---|
| ASN.1 IE body | Excluded from the main collection | Dedicated collection `ran{N}_ts_asn1_chunks` (P1.1) |
| IE field description tables | Omitted because there was no explicit rule | Dedicated collection `ran{N}_ts_ie_descriptions` (P1.1b) |
| Capability rows | P1.2 splitting alone sometimes missed row-level matches | Dedicated collection `ran{N}_ts_capabilities` (P1.1c) |

<a id="ts-body-parts"></a>
### 1.4 Selecting TS document versions and body parts

The Phase-3 KG parser, the Phase-7 latest-version and release-specific parsers, and Phase-11 TS-2 all select the body for a release by the same rule. The canonical implementation is `body_parts` in [`ts_release_slots.py`](../../../../../scripts/tsg/RAN/formal/common/phase-0/ts_release_slots.py). It uses `prefer_body` in [`docx_pick.py`](../../../../../scripts/tsg/RAN/formal/common/docx_pick.py) to distinguish cover pages and tracked-change copies. Separate selection rules could make a KG section and vector chunk point to different editions.

1. Read the `.docx` files in the release directory in filename order, merging the `source` slot and its paired `derived` slot. For identical filenames, use the `source` file (`release_docx`).
2. If any filename ends in `_cover`, remove those files first. Run `prefer_body` on the remaining candidates and use all results as body parts. If only `_cover` files exist, the body list is empty. This multipart signal is more specific than finding the word `cover` somewhere in a filename.
3. Without `_cover`, run `prefer_body` on all candidates. When multiple files remain and some have `_s` in their names, use those parts. Otherwise, take the last file in filename order among names without `_`. If none qualifies, use the first remaining candidate.
4. `prefer_body` removes cover names (`COVER_NAME` recognizes terms such as `cover`, `cover page`, and `coversheet`, excluding `coverage` and `recovery`). If every candidate at this step is named like a cover, keep the original candidates. Then remove any tracked-change copy ending in `rm` only if a matching clean copy ending in `cl` exists. Deleted text may survive in `w:del` in the tracked-change copy, so distinguish it from the clean copy.

RAN3 `38.475-030 rm/cl` is an example of a TS tracked-change and clean pair. The files sit directly below the specification directory with no `Rel-*` directory, so release-specific parsers do not read them. RAN1 `38760-1-010_rm/_cl` is a corresponding TR example. The Phase-3 guides preserve each WG's actual releases, part layout, exclusion reasons, and parsing counts.

<a id="shared-symbol-fonts"></a>
### 1.5 Shared symbol-font decoding and previous verification

The Phase-2 parsers for all five WGs use the same [`symbol_fonts.py`](../../../../../scripts/tsg/RAN/formal/common/symbol_fonts.py) and [`docx_text.py`](../../../../../scripts/tsg/RAN/formal/common/docx_text.py) entry points. The descriptions and counts below are verification records already preserved in the WG guides. They are not measurements from this review. See individual WG guides for document inputs, equations, captions, extraction results, and WG-specific cases.

> **Missing symbol-font declarations.** In some documents, a run rendered in Symbol has Times New Roman or Arial in `w:rFonts`, or no font recorded there, even though the character is still encoded in the Private Use Area (U+F020–F0FF). Examples include `codebook parameter \uf062` in a RAN1 final report, and the RAN4 final report figure title `The \uf061 and \uf062 parameters`. `symbol_fonts.settle_lost_fonts` consults symbol-font runs and `w:sym` in the same document. It converts a character only when all evidence for that slot points to the same symbol font, yielding characters such as `β` and `α`. When two fonts share the slot or there is no evidence, it keeps the character as stored, as with the list markers `\uf06c` and `\uf06e`. Fonts used for bullets in `numbering.xml` do not count as evidence. Both `docx_text.zip_part` and `docx_text.open_document` apply the conversion, so report, table, and footnote parsers see the same text. The five-WG final report text and footnote comparison identified 30 changed characters (RAN1: 10, RAN2: 3, RAN4: 17), all in the Private Use Area.

> **Possible list markers.** If an unrecognized-font Private Use Area character is the first non-whitespace character in a paragraph and is immediately followed by a tab, `settle_lost_fonts` preserves the private-use character instead of recovering an inferred letter from equivalent bytes elsewhere in the document. Existing rules apply to runs with an explicit recognized symbol font and to recoveries that do not yield letters. This check is an XML-order heuristic. It does not determine how `w:ptab`, deleted text, or fields display, or what the intended rendering was. Matching bytes elsewhere in the document do not establish the actual font or meaning of the target run.

> **Symbol fonts identified only in the font table.** A run may use an unmapped font name such as Mathematica1, Euclid Math One, or Euclid Symbol in `w:sym` or its font declaration, while the font table lists Symbol as its `w:altName`. When Word substitutes for an unavailable font, it records the substitute name in `altName` (MS-OI29500 Part 1 §17.8.3.1 d). In this case the glyph was rendered in Symbol. Without this mapping, the PRACH EVM window table in a 38.101-1 annex yields `2882-` instead of `288⋅2^-μ`, losing the multiplication dot and μ. `symbol_fonts.font_aliases` gathers alias names from the font table, and `settle_font_aliases` substitutes the alias in the run's font declaration and `w:sym` before applying the mapping. It leaves the text unchanged when the alias is absent or itself unmapped, because the font used to render the glyph is unknown. Conversion runs through `docx_text.zip_part` and `open_document`. A before-and-after comparison of 622,673 corpus DOCX files (including 73 that could not be opened) found changes in 2,145 paragraphs from 85 documents. All changed locations were Symbol glyphs converted to the intended characters, for example `where ⊗ represents convolution`, `Q=273∗12`, and `approximately Ο(m+tn)`. The text was unchanged in the two documents that used ZapfDingbats with Wingdings as the alternate name. None of the 280 five-WG final reports had changed paragraphs.

> **Font fallback lists.** A font declaration may contain a `;`-separated list such as `Mathematica1;Symbol` in LibreOffice output. LibreOffice renders using the first installed font in the list. Use a symbol mapping only when every name points to that same mapping (`symbol_fonts.table`; `_names` splits the list). If any name has no mapping, the document alone cannot establish which font rendered the text. Alias resolution for a font list (`_alias_of`) likewise applies only when all names resolve to the same mapping. For a run's font declaration, it also requires the run to contain only private-use characters and whitespace (`_symbol_run`). Private-use characters are interpreted as slots in a symbol font, which supports the symbol-rendering inference. Ordinary Latin text does not provide that evidence. For example, the green English summary in RAN3 `R3-220780` uses `Monotype Sorts;Wingdings` in its font declarations and has Wingdings as the font-table alternate. Without the run guard, the English text would turn into Wingdings symbols. The guard does not apply to a list that already resolves directly to one mapping, such as `Symbol;Symbol`.


<a id="cr-parser-inputs"></a>
### 1.6 CR inputs, cover pages, and records of unreadable files

The Phase-4 parsers for all five WGs collect `derived/Rel-*/TSG/` inputs with [`cr_inputs.collect`](../../../../../scripts/tsg/RAN/formal/common/cr_inputs.py) and [`cr_other_wg.collect`](../../../../../scripts/tsg/RAN/formal/common/cr_other_wg.py). The cover-page rules below distinguish the forms read by Phase-4 from the body text read by Phase-8. See each WG's Step-1 guide for input counts, pack classification, cover-page cases, and run results.

> **CR pack covers and standalone CR covers are different.** Exclude only pack covers (`_cover.docx`) from the CR inventory. Retain the cover of an individual CR, such as `… Cover page.docx`, `… Cover.docx`, or `… Coversheet.docx`, when it sits beside body text in the same folder with the same TDoc number. Phase-4 reads the CR form, which lives on the cover in such pairs. If cover and body produce records for the same TDoc, `deduplicate_by_tdoc` chooses the error-free record. Phase-8 produces body chunks and therefore excludes these individual covers (`cr_inputs.without_covers`).

> **Retain unreadable inputs in the inventory.** The CR list includes an unconverted `.doc`, an OLE file incorrectly named `.docx` instead of a ZIP, and an encrypted container. If a document cannot be opened, its record carries the TDoc, specification, CR number, and Release inferred from its filename, along with a `DOCX open failed` error. Excluding the file also removes the CR from its pack's CR list and `crCount`. For example, excluding the IRM-encrypted RAN5 pack `RP-240174` members `R5-241785`–`R5-241788` reduced `crCount` from 34 to 30. If the same TDoc has a readable copy, `deduplicate_by_tdoc` chooses the error-free record. The list is also retained in the output metadata `unconverted_doc`.


<a id="shared-equation-text"></a>
### 1.7 Shared OLE and MathType equation decoding

For equations in body text or table cells, add the linear notation read by `docx_text.chunk_text` to the chunk. Opening a document with `docx_text.open_document` or reading a part with `docx_text.zip_part` applies the shared decoding attributes. Without those entry points an OLE equation may appear only as `[EQUATION]`. Check two-dimensional layout and figure meaning against the [original document from the same version](../../../common/process/internal_user_manual.md#source-assets).

- **OLE objects.** Unlike OMML, Equation Editor 3.0 and MathType equations can be stored as `w:object`. [`ole_equation.annotate`](../../../../../scripts/tsg/RAN/formal/common/ole_equation.py) checks ProgIDs beginning with `Equation.` and also the part's `Equation Native` (MTEF) stream. This handles converted documents with blank or `Unknown` ProgIDs. It compares MTEF with the preview image and places the decoded linear text at the object's original location.
- **Equation pictures.** Some `w:drawing` or `w:pict` elements contain only WMF or EMF images, with no OLE object. `ole_equation.annotate_pictures` checks for `MathType` or `Design Science` signatures and a metafile format, then uses `preview_math` to attach the decoded text as the same attribute. Each picture in the unit must be an equation and must be readable. Units containing text boxes or OLE objects and collections of charts, canvases, or shapes are handled separately.
- **Composite figures.** A signature alone does not establish that an image is an equation. [`metafile_text.composite`](../../../../../scripts/tsg/RAN/formal/common/metafile_text.py) identifies a composite when EMF+ draws shapes or text directly, contains a bitmap or composite EMF, or has outer alphanumeric text not fully accounted for by text in the inner WMF or EMF. `docx_text.equation_image_data` excludes composites from equation decoding and retains the `[FIGURE]` marker. A figure that contains an equation somewhere in its text, table, or diagram remains a figure.
- **UTF-16 math characters.** A character outside the Basic Multilingual Plane in an EMF `EMR_EXTTEXTOUTW` record, such as `𝑃` = D835 DC43, is decoded into one character from the UTF-16 surrogate pair. `metafile_text._pair_dx` combines the advances of both code units. This avoids UTF-8 output errors and character-spacing splits caused by decoding each half separately.

See the applicable stage guide for WG input samples, changed-chunk counts, and observations from equation decoding. The shared implementation contract above does not report a new full-corpus check.

## 2. Search by material type

### 2.1 Collection tiers

```
Choose the collections relevant to the question
    ↓
┌───────────────────────────────────────────────────────────────────┐
│ Tier 1: ran{N}_ts_sections         (procedure and body text)      │
│ Tier 2: ran{N}_ts_asn1_chunks      (IE SEQUENCE structure)         │
│ Tier 3: ran{N}_ts_ie_descriptions  (IE field semantics)            │
│ Tier 4: ran{N}_ts_capabilities     (individual capability rows)   │
└───────────────────────────────────────────────────────────────────┘
    ↓ Check collection results against the original text and version
Write the answer
```

These tiers show what can be searched. Choose collections the WG has built. The default semantic search tool, `board_semantic_probe.py`, returns results per input `collection`. Configure probes for the body text, IE structures, field descriptions, or capability rows that the question calls for.

### 2.2 WG coverage and historical collection sizes

These figures were recorded when the collections were built. See §3.2 for the current run steps. Actual output sizes vary with the input and versions selected on each PC.

There are two historical RAN2 IE description counts, 727 below and 700 in §5. Use the generation and load reports for the same version together with input and point IDs to verify current counts and retention.

| Tier | RAN1 | RAN2 | RAN3 | RAN4 | RAN5 |
|---|---|---|---|---|---|
| 1 ts_sections | Yes | Yes | Yes | Yes | Yes |
| 2 ts_asn1_chunks | N/A | 2,365 | 2,995 | N/A | Stage not enabled |
| 3 ts_ie_descriptions | N/A | 727 | Different RAN3 DOCX pattern, requires further measurement | N/A | 3 |
| 4 ts_capabilities | N/A | 1,716 | N/A | N/A | No 38.306 format |

## 3. Detecting violations and preventing regressions

### 3.1 Automated reporting tool

```bash
# Report TS pattern occurrences and matching chunk counts in declared collections for all five WGs.
python3 scripts/common/validation/audit_extraction_completeness.py --all --all-collections
```

The tool reads the lexically last DOCX in each specification folder and the declared TS body and ASN.1 collections. `--all-collections` adds the declared TDoc, CR, and TR collections. It reports original-text occurrences for patterns A–F and counts of chunks containing those patterns, with query failures displayed as errors. RP pattern F counts RP numbers mentioned in TS text. It does not check loading of original RP-WID documents.

Original-text occurrences and chunk counts have different scopes and units. Their ratio does not measure extraction coverage or missing item rates. The tool has no PASS/FAIL verdict or failure exit code. To complete a phase, match original item IDs to parsed and loaded point IDs from the same version and verify that PRESERVE items survived.

### 3.2 Standard Phase-7 pipeline for main and auxiliary collections

Phase-7 builds the main collection followed by the applicable WG auxiliary collections.

```bash
# Step 1: Main pipeline (TS section vector database).
python3 scripts/tsg/RAN/formal/RAN{N}/phase-7/ts-parser/01_parse_ts_sections.py
python3 scripts/tsg/RAN/formal/RAN{N}/phase-7/qdrant/01_load_qdrant.py

# Step 2: Auxiliary pipeline (separate collections for ASN.1, IE descriptions, and capability rows).
#   wrapper: scripts/tsg/RAN/formal/common/phase-7/run_phase7_auxiliary.py
python3 scripts/tsg/RAN/formal/common/phase-7/run_phase7_auxiliary.py --wg RAN{N} --apply
```

**ASN.1, IE descriptions, and `_p12` loading** uses [`apply_p1_to_wg.sync_collection`](../../../../../scripts/tsg/RAN/formal/common/phase-7/apply_p1_to_wg.py). It derives point IDs from `chunkId` and checks for duplicates. It embeds and upserts new chunks or chunks whose text changed. For identical text, it reuses the vector and updates the payload. By default, it preserves existing points not listed in the input.

P1.2's `replace_specs` call requires complete input for each selected specification. After the upsert it clears the existing IDs for those specifications that are absent from the new list. Use `prune=True`, which clears unlisted points across the entire collection, only in a separate call after confirming the full input and a recovery copy. A failure can leave previously completed upserts and payload updates in place. Reconcile the input and collection again on rerun.

**Capability loading** uses a dedicated route for RAN2 TS 38.306. [`p1_1c_extract_capability_rows.py`](../../../../../scripts/tsg/RAN/formal/common/phase-7/p1_1c_extract_capability_rows.py) uses `capability_source_bootstrap.prepare` to prepare a record linking original file SHAs to actual table rows. [`capability_source_rows.native_chunks`](../../../../../scripts/tsg/RAN/formal/common/phase-7/capability_source_rows.py) verifies that record and builds row-level chunks. Running with `--apply` invokes [`reconcile_capability_source_rows.reconcile`](../../../../../scripts/tsg/RAN/formal/common/phase-7/reconcile_capability_source_rows.py). Without `--apply`, it previews the source row record and extraction output without updating the collection.

Before writing, the capability reconciliation tool saves a recovery copy of parsed outputs and all collection payloads and vectors. It verifies that the original files, code, and existing points are unchanged since preparation. It upserts new and changed points and, at the initial migration, removes only previous IDs named in the review record. It then reads back payloads, vectors, and parsed outputs and checks them against expected values. If a failure occurs, it attempts to restore its own changes. If concurrent changes prevent it from establishing recovery conditions, it preserves the recovery copy and failure record. Stop other jobs that write to the affected collection or parsing output while this tool runs.

WG auxiliary stage matrix

| WG | Dedicated ASN.1 collection (P7-V13) | Dedicated IE descriptions collection (P7-V14) | Dedicated capability collection (P7-V15) |
|---|---|---|---|
| RAN1 | N/A (PHY) | N/A | N/A |
| RAN2 | 38.331/38.355 → ran2_ts_asn1_chunks | 38.331 → ran2_ts_ie_descriptions | 38.306 → ran2_ts_capabilities |
| RAN3 | 38.413/38.423/38.473/38.463 → ran3_ts_asn1_chunks | N/A (pattern absent) | N/A (38.306 absent) |
| RAN4 | N/A (RF/EMC) | N/A | N/A |
| RAN5 | Stage not enabled | 38.523-1/3 → ran5_ts_ie_descriptions | N/A |

Phase-11 TS updates call the same WG auxiliary stages after the main load. Check `auxiliary_status` and the overall update status for a failed auxiliary stage. Rerun it before judging completion.

### 3.3 Phase completion gates

Apply these requirements in `docs/tsg/RAN/formal/RAN{N}/phase-{3,6,7,8,9}/design-spec/*.md`.

- G1: Chunk size (see chunking_standards.md — HARD_MAX=6,500).
- G2: ASN.1 IE body loaded (RAN2/3 Phase-7) — `ran{N}_ts_asn1_chunks` exists.
- **G3**: IE field description tables loaded (RAN2 Phase-7) — `ran{N}_ts_ie_descriptions` exists. Check original items, parsed chunks, and loaded IDs from the same version and verify a missing item rate of < 5%.
- **G4**: Individual capability rows chunked (RAN2 Phase-7) — `ran{N}_ts_capabilities` exists where 38.306 applies.
- G5: Review the pattern report. Verify that PRESERVE items were retained by matching original item IDs to the parsed and loaded point IDs from the same version. A pattern report alone does not establish completion.

## 4. Policy changes

The entry below records a former option and does not define the current collection scope. For current RP-WID coverage, use the canonical reference in §1.1.

| Category | Location | Destination collection | Rationale |
|---|---|---|---|
| **E. RP-WID body** (optional) | RP-XXXXXX DOCX | `ran{N}_rp_tdocs` (separate new collection, low priority) | Quote the original rationale for a change |

The operational target at the time, “missing item rate < 20% for PRESERVE categories A–E,” is retained as a historical decision. Do not apply it to the ratio of original-text occurrences to chunks in the current reporting tool. Follow §3.1 for current verification.

| Date | Change | Rationale |
|---|---|---|
| 2026-04-29 | 760 ASN.1 sections: from exclusion in the main collection to loading in a dedicated collection | 4Q use case evaluation found IE text was not retrievable |
| 2026-04-29 | HARD_MAX from 7,500 to 6,500 with precise tiktoken counting | 36 zero vectors detected |
| **2026-05-02** | **IE field description tables: from exclusion to loading in a dedicated collection** | Detected a gap: 755 in RAN2 DOCX input, 0 in the collection |
| **2026-05-02** | **Introduced a dedicated collection for individual capability rows** | P1.2 splitting alone did not match 38.306 rows reliably |
| **2026-05-02** | **Documented the PRESERVE allowlist** (this standard) | Prevent recurrence of omissions in routine builds |
| **2026-05-04** | **Fixed stale `tokenCount` in chunker.py** (`split_existing_chunk` always recounts with tiktoken, with `_force_split_by_chars` as the last resort) | Splitting reduced remaining HARD_MAX violations from 2,579 to 0. Trusting the payload field let violations pass silently. |

## 5. Required design-spec updates for all five WGs

Apply the following rules to all phase-{3,6,7,8,9} design-spec Markdown files across the five WGs.

- P7-V11 HARD_MAX = 6,500 tokens.
- P7-V12 EMBEDDING_MODEL = use the encoder declaration (`embedding_registry`). Check that the parser, search tool, and loader encoders and the chunker's tokenizer follow the same declaration. See [chunking standard §6.3](chunking_standards.md) for the current chunker's bge-m3 selection and the model change procedure.
- **P7-V13**: Load ASN.1 IE bodies into a dedicated collection (RAN2/3).
- **P7-V14**: Load IE field description tables into a dedicated collection (RAN2).
- **P7-V15**: Load individual capability rows into a dedicated collection (RAN2 38.306).

### Historical rollout record

| WG | P7-V13 (ASN.1) | P7-V14 (IE descriptions) | P7-V15 (Capabilities) | Rollout status |
|---|---|---|---|---|
| RAN1 | N/A (PHY) | N/A | N/A | Pending manual action (`ran1_user_guide.md`) |
| RAN2 | 2,365 chunks | 700 chunks | 1,716 rows | Complete |
| RAN3 | 2,995 chunks | N/A (38.4xx pattern absent) | N/A | Complete |
| RAN4 | N/A (RF/EMC) | N/A | N/A | Complete |
| RAN5 | N/A (fewer than 3) | 3 chunks (P7-V16) | N/A | Complete |

The counts, the requirement for manual RAN1 corrections, and the reference to `ran1_user_guide.md` are historical records. For current work, use the delegation rules below. The old guide is not a current runbook.

> **Design-spec edit authority is the same across the five WGs.** For RAN1–5, the agent follows [AGENTS.md §3.1](../../../reference/AGENTS.md) in deciding on format, measurement, and semantic changes.
> Compare original documents, current design specs, executable code, and observations. Record why the change is needed and what it affects. Keep affected specs, code, outputs, and guides in agreement, and verify with actual runs, negative cases, and regression tests.

## 6. References

- `docs/tsg/build/standards/chunking_standards.md` (chunk size policy)
- `docs/tsg/build/standards/reembedding_policy.md` (re-embedding policy)
- `docs/tsg/build/standards/data_collection_scope.md` (processing routes by material type and selecting local collection scope)
- `scripts/common/validation/audit_extraction_completeness.py` (reporting tool)
