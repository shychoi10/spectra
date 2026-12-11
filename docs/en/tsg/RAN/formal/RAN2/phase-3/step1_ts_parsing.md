# Step 1 — TS parsing and JSON-LD generation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-3/step1_ts_parsing.md)

## Overview

Extract section hierarchies, table and figure metadata, and cross-references from 14 3GPP RAN2 TS documents and generate JSON-LD.

This step records table and figure numbers, captions, and containing sections. To see cell contents or how a figure or equation appears, open the local source DOCX. Phase 7 builds the body-text chunks and embeddings used for search.

### Saving and recovering the parse outputs

`parse_ts_docx.py` publishes the per-release JSON files, `parse_summary_release.json`, and any deletions of old outputs for skipped releases together. Each file is replaced atomically. The shared publisher restores earlier versions of changed files on an exception or `KeyboardInterrupt`. The rollback depends on the process handling the exception. If it was forcibly stopped or power was lost, check the outputs against the summary before rerunning. This publishing procedure covers parser JSON only. Later conversion and database loading have their own checks.

## Stage

| Stage | Work | Recorded status |
|-------|------|-----------------|
| 1-1 | Parse TS DOCX files | Complete |
| 1-2 | Generate JSON-LD instances | Complete |
| 1-3 | Validate JSON-LD | Complete |

## Pipeline

```text
14 TS DOCX inputs
  1. Detect heading styles: Heading 1–8, excluding TH, NO, ZA, ZB, ZT, and ZU
  2. Identify numeric and lettered section numbers
  3. Find the closest numbered parent
  4. Recognize Void sections
  5. Parse table and figure captions
  6. Detect clause and section references
  7. Detect ASN.1 (38.331)
    ↓
Generate JSON-LD with generate_ts_jsonld
  - 14,420 Section, 900 TSTable, 1,969 TSFigure, 59 Spec Extension instances
    ↓
Check ID uniqueness, parents, counts, and hierarchy with validate_ts_jsonld
    ↓
17,348 JSON-LD instances in four files (7,702 KB)
```

## RAN2 input characteristics (previous latest-only build)

| Item | RAN2 | Notes |
|------|------|-------|
| TS count | **14** (38.3xx and 37.324) | L2/L3 protocol series |
| Section | **3,835** | Incremented by one |
| Largest TS | **38.331** (1,470 sections) | RRC protocol |
| Heading depth | **1–8** | Includes Heading 7 and 8 |
| TSTable | **254** | |
| TSFigure | **545** | |
| Void sections | **42** | |
| Cross-references | **1,114** | |
| ASN.1 | **9,681 lines** (38.331) | Present in the sections but not retained as body text |
| Excluded heading styles | **TH, NO, ZA, ZB, ZT, ZU** | Custom styles |

## Stage 1-1 — TS DOCX parsing

### Parsing rules

- **Heading styles.** RAN2 detects Heading 1–8. RAN1 uses Heading 1–6 for the regular hierarchy.
- **Excluded styles.** TH is for table headings, NO for numbered outlines, and ZA, ZB, ZT, and ZU are custom styles excluded from heading detection.
- **Section numbering.** Recognize numeric IDs such as `5.1.3.2` and lettered IDs such as `A` and `A.1`.
- **Parents.** `build_hierarchy` in `scripts/tsg/RAN/formal/common/ts_section_number.py` chooses the closest numbered ancestor that exists. For `4.2.1.7`, it considers `4.2.1`, `4.2`, and `4` in order. When a number appears more than once, it picks the nearest preceding occurrence or, if none precedes, the first following one. Heading styles are not evidence of parentage because documents use different styles at the same depth. The parser falls back to the heading-level stack only for headings outside the numbering grammar and sections without a numbered ancestor. Recalculate `level` from the resulting tree: 1 at a root and one above the parent level elsewhere. Thus `A.1` under `A` has level 2 even if its style is Heading 1.
- **Recover malformed numbers.** `HeadingSequence.recover` in the same module accepts a heading with a malformed number, such as a typo or a missing space, only when the document sequence proves the expected next number. It records `Recovered section number` on acceptance. If the sequence does not support it, it records `Invalid section number` and creates no section.
- **Headings in body styles.** `HeadingSequence.promote` can recognize a body-styled paragraph, usually `Normal`, as a heading when it has the form number-tab-title and the number follows the expected sequence. It records `Promoted non-heading paragraph`. Two ambiguous cases need additional evidence from the next numbered paragraph. A one-component number must begin the chapter after the previous section's chapter, and the next numbered paragraph must be a child (for example `7.1` after `7`). When space replaces the tab, the next numbered paragraph must be a child or the next sibling of either the heading or one of its ancestors (for example `11.3.2` after `11.3.1.7`). Requiring a child in this case would miss leaf clauses such as 38.104 §11.3.1.7. Numbers ending in a dot, such as `7.` and `7.1.` followed by a tab, belong to numbered lists. The test procedure steps in RAN5 38.533 and 38.521-1 would otherwise satisfy the sequence and child checks. This rule skips TH, TF, and toc styles.
- **Captions and prose in heading styles.** `heading_styled_role` in `scripts/tsg/RAN/formal/common/docx_text.py` uses `docx_text.not_heading` to filter paragraphs with a heading style in `HEADING_LEVEL_MAP` that do not begin a section. It classifies a colon-delimited table caption (such as Table 6.6.5.5.2-1) as `TH`, a figure caption as `TF`, and everything else as `Normal`. No table or figure changed in the recorded RAN2 parse.
  - Apply this rule only to paragraphs with a heading style. Applying it to every paragraph would turn a `TH` caption containing only the number without a colon (such as 38.212 Table 4.1-1) into body text and hide the table.
- **Annex headings.** `split_annex_heading` recognizes the annex letter and title in Heading 8 or 9 paragraphs with an annex heading such as `Annex A (informative): Change history`. Otherwise it applies the usual numbering grammar, for example `A.1` followed by a tab and title. If neither pattern applies, it leaves the paragraph out of the hierarchy instead of inventing a section ID from the opening characters. For a heading ending at the colon (such as `Annex G (normative):`), `HeadingSequence.take_annex_title` may move the next paragraph out of the body and use it as the title, logging `Annex title from next paragraph`. It does not take a numbered paragraph, an annex heading, or a TH, TF, or toc paragraph. The resulting title also determines whether to exclude the section as change history or references.
- **Void sections.** Recognize `Void` when it is the only text in the title or body.
- **Repeated headings.** On a repeated section number, record `Duplicate section ID` and use `section_by_id` to attach the following body text, tables, and figures to the existing section with that number. Do not discard them or attach them to the preceding section.
- **Tables and figures.** Parse the caption number and attach the object to the containing section through `enclosing_section_id`. Use the caption number as a fallback only when no section precedes the caption, since the source number may be incorrect or unchanged after moving a clause.
- **Cross-references.** `scripts/tsg/RAN/formal/common/ts_citation.py` defines citation parsing for all five WGs. Detect and separate citations to other documents before searching the remaining text for local clause, subclause, Section, and Annex references, including plural forms. Create an edge to a clause in a different document only when it is in scope and exists in that release. Skip cells in change history tables.
  - Missing an external citation can redirect the reference to a local section with the same number. Counts alone may not detect that error. After changing the rule, compare examples of added and removed edges with the source.
  - Accept punctuation between the specification and the clause label, such as an opening parenthesis in `TS 38.213 [13] (clauses 9 and 10)`. Otherwise a 38.331 information-element section may appear to cite its own sections 9 and 10.
  - A bibliography marker can follow a clause directly without `of`, as in `Annex A.3.3 [15]` or `clause 6.2.3G [4]`. Match those after citations that explicitly name the document (such as `TS 38.213 clause 7.7.1 [6]`). Missing the implicit citation would resolve the clause in the current document.
  - Recognize a letter suffix (`5.3B.1.2`), a variant suffix (`6.2.2_1.3`), a dashed suffix (`4.2-1`), and a single-letter final component (`9.A`). In `clause 9.A, clause 9.1.5`, missing the first suffix can cause the second clause to resolve locally. For invalid suffixes or final components such as `4.2-1` as a table number, placeholder `8.2.X`, or typo `9.2.A`, check the truncated section rather than guessing another number.
  - A list such as `clauses 5, 6 and 7`, `7.5.2/7.6.2`, or `4 through 6` refers to the same document. Expand ranges to include intervening sections, and skip only parenthesized headings and table numbers between the clause number and `of` or `in` followed by the document ID.
  - Let each regular-expression branch consume whitespace and conjunctions in only one place. If two positions can consume the same whitespace, failing to match a long list can double the possible paths at every join and stall parsing.
- **ASN.1.** The recorded parse detected 9,681 lines, primarily in 38.331, associated with the containing sections but not stored as body text.

### Input

```text
# Store each release's final version in its own directory.
# Files directly inside the spec directory are outside this layout.
data/corpus/tsg/RAN/formal/TS/RAN2/{source,derived}/{spec_number}/{release}/{filename}.docx
```

Results for the highest release of each of the 14 TS documents:

| Spec | Release | Version | Parts | Sections | Tables | Figures | Body file |
|------|---------|---------|------:|---------:|-------:|--------:|-----------|
| 37.324 | Rel-19 | 19.0.0 | 1 | 53 | 3 | 7 | `37324-j00.docx` |
| 38.300 | Rel-19 | 19.2.0 | 1 | 616 | 14 | 129 | `38300-j20.docx` |
| 38.304 | Rel-19 | 19.2.0 | 1 | 90 | 1 | 1 | `38304-j20.docx` |
| 38.305 | Rel-19 | 19.1.0 | 1 | 552 | 74 | 133 | `38305-j10.docx` |
| 38.306 | Rel-19 | 19.2.0 | 1 | 128 | 14 | 0 | `38306-j20.docx` |
| 38.314 | Rel-19 | 19.0.0 | 1 | 73 | 87 | 0 | `38314-j00.docx` |
| 38.321 | Rel-19 | 19.2.0 | 1 | 327 | 32 | 132 | `38321-j20.docx` |
| 38.322 | Rel-19 | 19.2.0 | 1 | 103 | 7 | 16 | `38322-j20.docx` |
| 38.323 | Rel-19 | 19.1.0 | 1 | 135 | 11 | 26 | `38323-j10.docx` |
| 38.331 | Rel-19 | 19.2.0 | 1 | 1,499 | 5 | 65 | `38331-j20.docx` |
| 38.340 | Rel-19 | 19.0.0 | 1 | 66 | 2 | 8 | `38340-j00.docx` |
| 38.351 | Rel-19 | 19.1.0 | 1 | 61 | 1 | 7 | `38351-j10.docx` |
| 38.355 | Rel-19 | 19.1.0 | 1 | 138 | 0 | 12 | `38355-j10.docx` |
| 38.391 | Rel-19 | 19.2.0 | 1 | 46 | 3 | 10 | `38391-j20.docx` |
| **Total** | | | **14** | **3,887** | **254** | **546** | |

> The table uses `version`, `parts`, `sections`, `tables`, and `figures` under `per_spec_release` in `ontology/output/tsg/RAN/formal/parsed_ts/RAN2/parse_summary_release.json`. Body filenames come from `ts_release_slots.body_parts` run against the corresponding release directory.

> Follow the [shared TS body selection rules](../../../../build/standards/extraction_policy.md#ts-body-parts) for choosing versions and parts. `find_body_parts` calls the shared `body_parts`. The tables and notes here record the selected inputs, parts, and parser results for this WG.

### Output

The release-aware parser uses `data/corpus/tsg/RAN/formal/TS/RAN2/source/{spec}/{release}/` to determine input scope and also considers the corresponding DOCX candidates under `derived`. It writes one `ts_{spec}_Rel-{NN}.json` file per specification/release pair (59 in the recorded run).

```text
ontology/output/tsg/RAN/formal/parsed_ts/RAN2/
├── ts_37.324_Rel-15.json … ts_37.324_Rel-19.json
├── ts_38.300_Rel-15.json … ts_38.300_Rel-19.json
├── …                          # One file per spec and release (59 total)
├── ts_38.331_Rel-15.json … ts_38.331_Rel-19.json
└── parse_summary_release.json # Release-aware totals
```

> The 59 pairs include nine for Rel-15, 11 for Rel-16, 12 for Rel-17, 13 for Rel-18, and 14 for Rel-19. Not every specification exists in every release. Filenames preserve the dot in spec numbers, as in `ts_38.331_…`.

### Results summary

`total` in `parse_summary_release.json` aggregates the 59 pairs.

| Item | Count | Key under `total` |
|------|-------|-------------------|
| Specification/release pairs | 59 | `spec_releases` |
| Specifications | 14 | `specs` |
| Section | 14,420 | `sections` |
| TSTable | 900 | `tables` |
| TSFigure | 1,969 | `figures` |
| Void sections | 170 | `void_sections` |
| Section references | 4,471 | `references` |
| TS references | 2,539 | `references_spec` |
| Warnings | 106 | `warnings` |

## Stage 1-2 — Generate JSON-LD instances

### ID patterns (Spec §6)

| Class | Pattern | Example |
|-------|---------|---------|
| Section | `{specNumber}-{release}-{sectionNumber}` | `38.331-Rel-15-5.3.5.1` |
| TSTable | `{specNumber}-{release}-T{tableNumber}` | `38.305-Rel-16-T5.7.2-1` |
| TSFigure | `{specNumber}-{release}-F{figureNumber}` | `38.300-Rel-15-F4.2.2-1` |

### Abbreviated specification numbers

The TDoc_List workbook may record specification numbers in these abbreviated forms.

| Abbreviation | Normalized number | Evidence |
|--------------|-------------------|----------|
| 38.3 | 38.300 | Confirmed in TDoc_List |
| 38.34 | 38.340 | Confirmed in TDoc_List |

### Output files

The release-aware files go under `ontology/output/tsg/RAN/formal/instances/phase-3/RAN2/release-aware/`.

| File | Size | Instances | Contents |
|------|------|-----------|----------|
| `sections.jsonld` | 6,787 KB | 14,420 | Section nodes, hierarchy, and references |
| `ts_tables.jsonld` | 278 KB | 900 | TSTable nodes |
| `ts_figures.jsonld` | 599 KB | 1,969 | TSFigure nodes |
| `spec_extensions.jsonld` | 38 KB | 59 | `hasSection` links from Specs to sections, by specification and release |
| **Total** | **7,702 KB** | **17,348** | |

### Relationship rules

| Relationship | Applies to |
|--------------|------------|
| `belongsToSpec` | Each Section and the Spec it belongs to |
| `hasSection` | Spec to level 1 sections only |
| `parentSection` / `hasSubSection` | Sections at levels above 1 and their parents |
| `containsTable` / `tableInSection` | Section and its tables |
| `containsFigure` / `figureInSection` | Section and its figures |
| `referencesSection` / `referencedBySection` | Section and the sections it references |

## Stage 1-3 — JSON-LD validation

### Checks (Spec §10)

| Category | Rule | Recorded result |
|----------|------|-----------------|
| Integrity | Section IDs are unique. | PASS |
| Integrity | Parent sections exist. | PASS |
| Integrity | Spec nodes exist. | PASS |
| Integrity | Tables and figures link to a Section. | PASS |
| Counts | Outputs match the expected counts. | PASS |
| Hierarchy | The child level is one greater than the parent level. | PASS |
| Hierarchy | Level 1 sections have no parent. | PASS |
| Hierarchy | Only level 1 sections are linked from the Spec by `hasSection`. | PASS |

## Scripts

| Script | Purpose |
|--------|---------|
| `scripts/tsg/RAN/formal/RAN2/phase-3/ts-parser/parse_ts_docx.py` | Parse TS DOCX files. |
| `scripts/tsg/RAN/formal/RAN2/phase-3/ts-parser/generate_ts_jsonld.py` | Generate JSON-LD. |
| `scripts/tsg/RAN/formal/RAN2/phase-3/ts-parser/validate_ts_jsonld.py` | Validate JSON-LD. |

## Run

```bash
# 1. Parse TS DOCX files.
python scripts/tsg/RAN/formal/RAN2/phase-3/ts-parser/parse_ts_docx.py

# 2. Generate JSON-LD.
python scripts/tsg/RAN/formal/RAN2/phase-3/ts-parser/generate_ts_jsonld.py

# 3. Validate JSON-LD.
python scripts/tsg/RAN/formal/RAN2/phase-3/ts-parser/validate_ts_jsonld.py
```

## File locations

```text
data/corpus/tsg/RAN/formal/TS/RAN2/{source,derived}/{spec}/{release}/  # DOCX by spec and release
ontology/
├── output/tsg/RAN/formal/
│   ├── parsed_ts/RAN2/                                      # 59 ts_{spec}_Rel-{NN}.json files and parse_summary_release.json
│   └── instances/phase-3/RAN2/
│       └── release-aware/                                   # Four release-aware JSON-LD files
```

## Related documentation

- [Phase 3 overview](README.md)
- [Step 2 — Neo4j loading](step2_neo4j_loading.md)
- [Step 3 — Validation](step3_validation.md)
- [TS structure ontology build guide](../../../../../common/process/internal_ontology_guide.md) ([formal schema](../../../../../../../ontology/schema/tdoc-ontology.ttl))

## Change log

| Date | Change |
|------|--------|
| 2026-03-31 | Initial parse: 3,834 sections, 254 tables, and 545 figures. |
| 2026-03-31 | Detected 1,114 cross-references. |
| 2026-03-31 | Detected 42 Void sections. |
| 2026-03-31 | Recorded PASS on all eight JSON-LD checks. |
| 2026-06-10 | Changed parsing, generation, and validation to work by specification and release, without altering stored data during those steps. Release Integrity R1–R6 passed. Added the release token to `sectionId`, keyed Spec nodes by `(specNumber, release)`, and added `specInRelease` and `specRelease`. See Spec Appendix A.1.3 for the parse baseline. Completed the Stage 5 Neo4j reload and deferred Qdrant (see §3.6). |
| 2026-10-17 | Corrected cross-document citation parsing with `ts_citation`, then parsed and loaded again. `REFERENCES_SECTION` increased from 3,799 to 4,471 and `REFERENCES_SPEC` from 1,868 to 2,539. Sections, tables, figures, and hierarchy did not change across 60 structure files. Section edges pointing to another TS increased from 260 to 532. CQ validation passed 49/49. |
