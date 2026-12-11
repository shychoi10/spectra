# Step 1: Parse TS and generate JSON-LD

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-3/step1_ts_parsing.md)

## Overview

Extract the section hierarchy, table and figure metadata, and cross-references from the release-specific DOCX files of 23 RAN3 TS in the 38.4xx series (115 spec-release pairs). Generate JSON-LD instances from the results.

### Save and recover parsing results

`parse_ts_docx.py` uses atomic replacement for each file. It stages the release-specific parse files, `parse_summary_release.json` and deletion of prior files for skipped releases in one publication operation. If an exception or `KeyboardInterrupt` occurs, the shared publication function restores files it already changed. Recovery relies on process exception handling. After a power loss or forced termination, check the results and the summary before rerunning. This transaction covers parser JSON only. The subsequent conversion and database load have their own checks.

## Stages

| Stage | Task | Status |
|------|-------|--------|
| 1-1 | Parse TS DOCX | Complete |
| 1-2 | Generate JSON-LD instances | Complete |
| 1-3 | Validate JSON-LD | Complete |

## Pipeline

```
TS DOCX (23 specs × 5 releases = 115 spec-release pairs)
        │
        ▼
┌───────────────────────────────────────────┐
│ 1. Detect heading styles (1–7, 8 Annex)   │
│    No styles 6/7 in the development input │
│ 2. Read section numbers (5.1.3.2 or A.1)  │
│ 3. Find the closest numbered ancestor     │
│ 4. Detect Void sections                   │
│ 5. Read table and figure captions         │
│ 6. Detect cross-references                │
│ 7. Detect ASN.1 (38.413, 38.423, 38.473)   │
└───────────────────────────────────────────┘
        │
        ▼
┌───────────────────────────────────────────┐
│ Generate JSON-LD (generate_ts_jsonld)     │
│ Sections 16,281 / TSTables 64             │
│ TSFigures 1,924 / Spec extensions 115    │
└───────────────────────────────────────────┘
        │
        ▼
┌───────────────────────────────────────────┐
│ Validate JSON-LD (validate_ts_jsonld)     │
│ Unique IDs and valid parents              │
│ Expected counts and hierarchy depth       │
└───────────────────────────────────────────┘
        │
        ▼
JSON-LD instances (18,384 across 4 files, 7,466 KB)
```

## RAN3 TS parsing characteristics

| Metric | RAN3 | Notes |
|--------|------|-------|
| TS count | **23** (38.4xx) | One TS per interface. 38.475 has no `Rel-*` directory and is excluded. |
| Sections | **4,018** | |
| Largest TS | **38.473** (1,053) | F1AP protocol. 38.413 (NGAP) has 1,050. |
| Heading depth | **1–5** | Heading 6/7 not used. |
| TSTable | **12** | Caption-based. |
| TSFigure | **493** | |
| Void sections | **158** | 3.9% |
| Cross-references | **116** (Section), **205** (Spec) | Few Section references. |
| ASN.1 | **3 TS** (PL style) | PL paragraphs do not create Sections. |
| Small TS | **13 (57%)** | Fewer than 50 headings. |
| Excluded spec | **38.475** | No `Rel-*` directory (`excluded_specs`). |

> Counts above and under Characteristics of RAN3 sum the `sections`, `tables`, `figures`, `void_sections`, `total_references` and `total_references_spec` statistics for the highest release of each TS, all Rel-19, from `ontology/output/tsg/RAN/formal/parsed_ts/RAN3/ts_{spec}_Rel-19.json`. Heading depth and the ASN.1 row were observed separately.

## Stage 1-1: Parse TS DOCX

### Parsing strategy

- **Heading styles.** Detect Heading 1–7 and Heading 8 (Annex). Accept the `H6` alias. No Heading 6/7 was observed in the development input.
- **Section number extraction.** Recognize numeric (5.1.3.2) and alphabetic patterns (A, A.1).
- **Parent detection.** The parent is the nearest existing ancestor by number, checking `4.2.1`, then `4.2`, then `4` for a section numbered `4.2.1.7`. With repeated candidate numbers, use the closest preceding one, or the first following one if none precedes the section. Source documents can use different styles for headings of the same depth. Use the style-level stack only for headings outside the numbering grammar or numbered sections with no existing numbered ancestor. `build_hierarchy` in `scripts/tsg/RAN/formal/common/ts_section_number.py` is authoritative. Recalculate `level` from the tree: no parent means level 1, and otherwise use parent level + 1. For example, a Heading 1 paragraph numbered `A.1` has level 2 if it belongs to annex `A`.
- **Repair heading numbers.** Recover a typo or missing space after the number only when the document order shows it is the next heading. Record `Recovered section number`. Otherwise record `Invalid section number` and do not create a section. See `HeadingSequence.recover` in the same module.
- **Promote headings in body style.** When a non-heading paragraph (typically `Normal`) has the form number-tab-title and the number is next in sequence, promote it and record `Promoted non-heading paragraph`. In two ambiguous cases, also inspect the first subsequent numbered paragraph. For a one-component number, it must be the chapter after the preceding section's chapter and that later paragraph must be a child (for example `7.1` after `7`). When there is a space instead of a tab, the subsequent number must be a child, the candidate's next sibling or an ancestor's next sibling (for example `11.3.2` after `11.3.1.7`). Requiring a child would miss a leaf like 38.104 §11.3.1.7. Exclude numbers ending in a dot, such as `7.` or `7.1.` followed by a tab, because these are list items. Test procedures in RAN5 38.533 and 38.521-1 can otherwise meet both order and child conditions. Ignore TH, TF and toc styles. See `HeadingSequence.promote`.
- **Captions and prose in heading styles.** A paragraph assigned a style in `HEADING_LEVEL_MAP` is not a section if `docx_text.not_heading` identifies it as something else. A colon-form table caption follows TH behavior and a figure caption follows TF behavior, so it is associated with the table or figure. Other text follows Normal behavior. The authoritative function is `heading_styled_role` in `scripts/tsg/RAN/formal/common/docx_text.py`. No RAN3 table or figure was affected.
  - Run this check only on heading styles. Applying it to all paragraphs would turn a TH caption without a colon, such as 38.212 Table 4.1-1, into body text and drop the table.
- **Annex headings.** For an annex style (Heading 8 in this WG's `ANNEX_STYLES`), read the annex letter and title if it matches the annex header form, such as an informative annex with a change-history title. Otherwise parse the normal number grammar, as for `A.1` followed by a tab and title. If neither matches, do not manufacture a section from the first characters of the text. If the header ends without a title (for example `Annex G (normative):`), take the next paragraph when it is a title and remove it from the body. Record `Annex title from next paragraph`. Skip a next paragraph that is numbered, another annex header, or styled TH, TF or toc. Apply the change history and References exclusions using the recovered title. See `split_annex_heading` and `HeadingSequence.take_annex_title`.
- **Void detection.** Mark sections whose title or body contains only `Void`. The highest releases contain 158 (3.9%).
- **Duplicate headings.** When a number repeats, record `Duplicate section ID`. Attach subsequent text, tables and figures to the section already created with that ID via `section_by_id`, rather than discarding the content or attaching it to the preceding section.
- **Tables and figures.** Parse the caption number and attach each item to the containing section through `enclosing_section_id`. Use the caption number as a fallback only when no section precedes the caption, since the source number can be wrong or unchanged after a move. There are only 12 tables in the highest releases.
- **Cross-references.** The authoritative parser for all five WGs is `scripts/tsg/RAN/formal/common/ts_citation.py`. Remove all citations to other documents before reading local clause, subclause, Section or Annex references in the remaining text, including plural forms. Create an edge to a clause in another document only if it is in scope and exists in the same release. Skip table cells in the change history section.
  - Missing an external citation can incorrectly resolve it to a local section with the same number. Counts alone may not expose the error. After changing the parser, compare samples of added and removed edges against the source.
  - A comma or opening parenthesis can sit between the document number and clause label, as in `TS 38.213 [13] (clauses 9 and 10)`. Missing the parenthesis can cause a 38.331 IE section to link to local clauses 9 and 10.
  - A reference marker can immediately follow the clause without `of` (for example `Annex A.3.3 [15]` or `clause 6.2.3G [4]`). Match these last, after citations with an explicit document number such as `TS 38.213 clause 7.7.1 [6]`. Otherwise the annex in reference [15] may be interpreted as local.
  - Accept letter suffixes (`5.3B.1.2`), variant suffixes (`6.2.2_1.3`), dash suffixes (`4.2-1`) and a single-letter final component (`9.A`). Missing the last form in `clause 9.A, clause 9.1.5` can cause the second number to resolve locally. For a suffix or ending component that does not refer to an existing clause, try the truncated section number, as with a table number `4.2-1`, a placeholder `8.2.X` or typo `9.2.A`. Do not infer a different number.
  - In lists such as `clauses 5, 6 and 7`, `7.5.2/7.6.2` and `4 through 6`, the whole list refers to the same document. Expand ranges to include intervening sections. Between the clause number and `of` or `in` followed by a document ID, skip only parenthetical clause titles and table numbers.
  - Each regular-expression branch should match whitespace and conjunctions in a single place. Matching the same whitespace in two places can double the paths explored at each join when matching fails on a long list.
- **ASN.1.** PL-style paragraphs in 38.413 (NGAP), 38.423 (XnAP) and 38.473 (F1AP) do not create Sections.
- **Excluded TS 38.475.** The `source/38.475/` directory has DOC releases and ZIP files directly under the spec, without `Rel-*` subdirectories. `ts_release_slots.release_scope` returns this spec in `excluded_specs` with reason `no Rel-* subdir (legacy/Phase-0 gap)`.

> A range such as 3 through 7 marked Void is a block of reserved numbers, not a single section. `split_heading` returns the range as one number candidate, and the numbering check rejects it with `Invalid section number`. It neither contributes to the Void section count nor creates a Void section per number. The saved output has 11 such headings: two from 38.423 and three each from 38.460, 38.462 and 38.463. The regular expression is `_RANGE_HEAD_RE` in `scripts/tsg/RAN/formal/common/ts_section_number.py`.

### Characteristics of RAN3

- **13 small TS (57%).** Many small interface-layer TS have 3–12 sections.
- **Three large TS.** 38.473 (1,053 sections), 38.413 (1,050) and 38.423 (829) account for 73.0% of sections.
- **Few captioned tables.** Most IE definitions use ASN.1, leaving 12 captioned tables.
- **Void sections.** There are 158 (3.9%).

### Input

```
# Set release scope from source and consider converted DOCX files from derived.
# Files directly under a spec directory are not release-scoped input.
data/corpus/tsg/RAN/formal/TS/RAN3/{source,derived}/{spec_number}/{release}/{filename}.docx
```

The following results use the highest release of each of the 23 TS.

| Spec | Release | Version | Parts | Sections | Tables | Figures | Body file |
|------|---------|------|-------:|-----:|---:|----:|-----------|
| 38.401 | Rel-19 | 19.2.0 | 1 | 240 | 0 | 98 | `38401-j20.docx` |
| 38.410 | Rel-19 | 19.2.0 | 1 | 82 | 0 | 2 | `38410-j20.docx` |
| 38.411 | Rel-19 | 19.0.0 | 1 | 7 | 0 | 0 | `38411-j00.docx` |
| 38.412 | Rel-19 | 19.0.0 | 1 | 11 | 0 | 1 | `38412-j00.docx` |
| 38.413 | Rel-19 | 19.2.0 | 1 | 1,050 | 4 | 118 | `38413-j20.docx` |
| 38.414 | Rel-19 | 19.0.0 | 1 | 12 | 0 | 1 | `38414-j00.docx` |
| 38.415 | Rel-19 | 19.1.0 | 1 | 89 | 0 | 9 | `38415-j10.docx` |
| 38.420 | Rel-19 | 19.1.0 | 1 | 84 | 1 | 3 | `38420-j10.docx` |
| 38.421 | Rel-19 | 19.0.0 | 1 | 7 | 0 | 0 | `38421-j00.docx` |
| 38.422 | Rel-19 | 19.0.0 | 1 | 11 | 0 | 1 | `38422-j00.docx` |
| 38.423 | Rel-19 | 19.2.0 | 1 | 829 | 2 | 87 | `38423-j20.docx` |
| 38.424 | Rel-19 | 19.0.0 | 1 | 12 | 0 | 1 | `38424-j00.docx` |
| 38.425 | Rel-19 | 19.1.0 | 1 | 111 | 0 | 7 | `38425-j10.docx` |
| 38.455 | Rel-19 | 19.1.0 | 1 | 302 | 3 | 32 | `38455-j10.docx` |
| 38.460 | Rel-19 | 19.0.0 | 1 | 3 | 0 | 0 | `38460-j00.docx` |
| 38.461 | Rel-19 | 19.0.0 | 1 | 8 | 0 | 0 | `38461-j00.docx` |
| 38.462 | Rel-19 | 19.0.0 | 1 | 4 | 0 | 0 | `38462-j00.docx` |
| 38.463 | Rel-19 | 19.0.0 | 1 | 4 | 0 | 0 | `38463-j00.docx` |
| 38.470 | Rel-19 | 19.1.0 | 1 | 69 | 0 | 2 | `38470-j10.docx` |
| 38.471 | Rel-19 | 19.0.0 | 1 | 7 | 0 | 0 | `38471-j00.docx` |
| 38.472 | Rel-19 | 19.0.0 | 1 | 11 | 0 | 1 | `38472-j00.docx` |
| 38.473 | Rel-19 | 19.2.0 | 1 | 1,053 | 2 | 129 | `38473-j20.docx` |
| 38.474 | Rel-19 | 19.0.0 | 1 | 12 | 0 | 1 | `38474-j00.docx` |
| **Total** | | | **23** | **4,018** | **12** | **493** | |

> The table draws `version`, `parts`, `sections`, `tables` and `figures` from the highest release under `per_spec_release` in `ontology/output/tsg/RAN/formal/parsed_ts/RAN3/parse_summary_release.json`. Body filenames come from running `ts_release_slots.body_parts` on that release directory.

> Follow the [shared TS body selection contract](../../../../build/standards/extraction_policy.md#ts-body-parts) for version and part selection. `find_body_parts` calls the shared `body_parts` function. This page records the selected inputs, part layout and parser output for RAN3.

### Output

**Release-aware layout.** The parser processes input under `data/corpus/tsg/RAN/formal/TS/RAN3/source/{spec}/{release}/`. It writes one file per spec-release pair to `ts_{spec}_{release}.json`, keeping the dot in the spec number and the release key in the filename. The saved run covered **115 spec-release pairs**.

```
ontology/output/tsg/RAN/formal/parsed_ts/RAN3/
├── ts_38.401_Rel-15.json … ts_38.401_Rel-19.json
├── ts_38.413_Rel-15.json … ts_38.413_Rel-19.json   # NGAP
├── ts_38.423_Rel-15.json … ts_38.423_Rel-19.json   # XnAP
├── ts_38.473_Rel-15.json … ts_38.473_Rel-19.json   # F1AP
├── …                          # One file per spec-release pair (115 total)
└── parse_summary_release.json # Release-aware statistics
```

> The distribution is 23 each in Rel-15, Rel-16, Rel-17, Rel-18 and Rel-19 (23 distinct TS × five releases). Of the 24 specs in the 38.4xx series, **38.475 is excluded** (`excluded_specs`). `data/corpus/tsg/RAN/formal/TS/RAN3/source/38.475/` has its legacy DOC release directly under that directory and no `Rel-*` subfolder. The Phase 0 gap leaves a release-aware baseline of 23 specs.

### Results summary

The `total` object in `parse_summary_release.json` aggregates all 115 spec-release pairs.

| Metric | Count | Key under `total` |
|--------|------:|-------------------|
| spec-release | 115 | `spec_releases` |
| Specs | 23 | `specs` |
| Section | 16,281 | `sections` |
| TSTable | 64 | `tables` |
| TSFigure | 1,924 | `figures` |
| Void sections | 660 | `void_sections` |
| Section references | 934 | `references` |
| TS references | 1,059 | `references_spec` |
| Warnings | 23 | `warnings` |

## Stage 1-2: Generate JSON-LD instances

### Identifier patterns (Spec S6)

| Class | Pattern | Example |
|-------|---------|---------|
| Section | `{specNumber}-{release}-{sectionNumber}` | `38.413-Rel-15-8.2.1` |
| TSTable | `{specNumber}-{release}-T{tableNumber}` | `38.413-Rel-15-T8.2-1` |
| TSFigure | `{specNumber}-{release}-F{figureNumber}` | `38.413-Rel-15-F8.2-1` |

### Output files

The output directory is `ontology/output/tsg/RAN/formal/instances/phase-3/RAN3/release-aware/`.

| File | Size | Instances | Description |
|------|-----:|----------:|-------------|
| `sections.jsonld` | 6,794 KB | 16,281 | Section nodes with hierarchy and references |
| `ts_tables.jsonld` | 18 KB | 64 | TSTable nodes |
| `ts_figures.jsonld` | 593 KB | 1,924 | TSFigure nodes |
| `spec_extensions.jsonld` | 61 KB | 115 | `hasSection` relationships from each release-specific Spec to Sections |
| **Total** | **7,466 KB** | **18,384** | |

### Relationship rules

| Relationship | Condition |
|--------------|-----------|
| `belongsToSpec` | Each Section points to its Spec. |
| `hasSection` | The Spec points only to level 1 Sections. |
| `parentSection` / `hasSubSection` | Connect Sections below level 1 to their parent in both directions. |
| `containsTable` / `tableInSection` | Connect Sections to their Tables in both directions. |
| `containsFigure` / `figureInSection` | Connect Sections to their Figures in both directions. |
| `referencesSection` / `referencedBySection` | Connect Sections to their referenced Sections in both directions. |

## Stage 1-3: Validate JSON-LD

### Validation rules (Spec S10)

| Category | Rule | Result |
|----------|------|--------|
| Integrity | Unique Section IDs | PASS |
| Integrity | Resolving parent Section | PASS |
| Integrity | Resolving Spec | PASS |
| Integrity | Every table and figure lies within a Section | PASS |
| Statistics | Counts match expectations | PASS |
| Hierarchy | Child level equals parent level + 1 | PASS |
| Hierarchy | A level 1 Section has no parent | PASS |
| Hierarchy | Only level 1 Sections link directly from the Spec | PASS |

## Scripts

| Script | Purpose |
|--------|---------|
| `scripts/tsg/RAN/formal/RAN3/phase-3/ts-parser/parse_ts_docx.py` | Parse TS DOCX |
| `scripts/tsg/RAN/formal/RAN3/phase-3/ts-parser/generate_ts_jsonld.py` | Generate JSON-LD |
| `scripts/tsg/RAN/formal/RAN3/phase-3/ts-parser/validate_ts_jsonld.py` | Validate JSON-LD |

## Run

```bash
# 1. Parse TS DOCX
python scripts/tsg/RAN/formal/RAN3/phase-3/ts-parser/parse_ts_docx.py

# 2. Generate JSON-LD
python scripts/tsg/RAN/formal/RAN3/phase-3/ts-parser/generate_ts_jsonld.py

# 3. Validate JSON-LD
python scripts/tsg/RAN/formal/RAN3/phase-3/ts-parser/validate_ts_jsonld.py
```

## File locations

```
data/corpus/tsg/RAN/formal/TS/RAN3/{source,derived}/{spec}/{release}/  # Release scope from source; DOCX from both slots; 23 specs excluding 38.475
ontology/
├── output/tsg/RAN/formal/
│   ├── parsed_ts/RAN3/                                      # Intermediate files: 115 ts_{spec}_{release}.json and parse_summary_release.json
│   └── instances/phase-3/RAN3/
│       └── release-aware/                                   # Final release-aware output: 4 JSON-LD files
```

## Related documents

- [Phase 3 overview](README.md)
- [Step 2: Load Neo4j](step2_neo4j_loading.md)
- [Step 3: Validation](step3_validation.md)
- [TS structure ontology and deployment guide](../../../../../common/process/internal_ontology_guide.md) ([Formal schema](../../../../../../../ontology/schema/tdoc-ontology.ttl))

## Change history

| Date | Change |
|------|--------|
| 2026-04-06 | Completed the initial parse (4,044 Sections, 12 Tables, 498 Figures). |
| 2026-04-06 | Detected 155 Void sections. |
| 2026-04-06 | Detected cross-references (119 referencesSection and 202 referencesSpec). |
| 2026-04-06 | Passed all eight JSON-LD validation rules. |
| 2026-06-10 | Switched the parser to release-aware input. Read the final version for each release, added a release token to sectionId, used one Spec node per spec-release, and added specInRelease and specRelease. The Neo4j reload was deferred at that point. |
| 2026-10-17 | Reparsed and reloaded after correcting cross-document citations in `ts_citation` as described under Cross-references. REFERENCES_SECTION rose from 495 to 934 (452 added and 13 removed) and REFERENCES_SPEC from 939 to 1,059. Sections, tables, figures and the hierarchy stayed unchanged across all 115 structure files. Removed links that treated another document's section (for example, §6 of IETF RFC 5905) as a local one. Section edges into other TS rose from 21 to 83. All 49 CQs passed. |
