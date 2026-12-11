# Step 1 — TS parsing and JSON-LD generation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-3/step1_ts_parsing.md)

## Overview

Extract section hierarchies, table and figure metadata, and cross-references from eight 3GPP RAN1 TS documents and generate JSON-LD.

> Parsing, generation, and validation cover the final version for every in-scope release (36 specification/release pairs in the recorded run). The section ID pattern `{specNumber}-{release}-{sectionNumber}` includes the release (for example `38.214-Rel-15-5.1.3.2`). The release-aware output recorded here contains 3,949 sections, 2,376 tables, and 50 figures. The loaded Neo4j entities match those counts and section titles.

The counts and PASS results below are from a previous release-aware parse and load. Use the commands below for a new input and check the new output counts against that run's validation results.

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
8 TS DOCX inputs (tiers 1, 2, and 4)
  1. Detect heading styles: Heading 1–6, H6, and Heading 8–9
  2. Identify numeric and lettered section numbers
  3. Find the closest numbered parent
  4. Recognize Void sections
  5. Parse table and figure captions
  6. Detect clause and section references
    ↓
Generate JSON-LD with generate_ts_jsonld
  - 3,949 Section, 2,376 TSTable, 50 TSFigure, 36 Spec Extension instances
    ↓
Check ID uniqueness, parents, counts, and hierarchy with validate_ts_jsonld
    ↓
6,411 JSON-LD instances in four files (3,119 KB)
```

## Stage 1-1 — TS DOCX parsing

### Parsing rules

- **Heading styles.** Detect Heading 1–6, custom H6, and Heading 8–9 for annexes.
- **Section numbering.** Recognize numeric IDs such as `5.1.3.2` and lettered IDs such as `A` and `A.1`.
- **Parents.** `build_hierarchy` in `scripts/tsg/RAN/formal/common/ts_section_number.py` chooses the closest numbered ancestor that exists. For `4.2.1.7`, it considers `4.2.1`, `4.2`, and `4` in order. When a number appears more than once, it picks the nearest preceding occurrence or, if none precedes, the first following one. Heading styles are not evidence of parentage because documents use different styles at the same depth. The parser falls back to the heading-level stack only for headings outside the numbering grammar and sections without a numbered ancestor. Recalculate `level` from the resulting tree: 1 at a root and one above the parent level elsewhere. Thus `A.1` under `A` has level 2 even if its style is Heading 1.
- **Recover malformed numbers.** `HeadingSequence.recover` in the same module accepts a heading with a malformed number, such as a typo or a missing space, only when the document sequence proves the expected next number. It records `Recovered section number` on acceptance. If the sequence does not support it, it records `Invalid section number` and creates no section.
- **Headings in body styles.** `HeadingSequence.promote` can recognize a body-styled paragraph, usually `Normal`, as a heading when it has the form number-tab-title and the number follows the expected sequence. It records `Promoted non-heading paragraph`. Two ambiguous cases need additional evidence from the next numbered paragraph. A one-component number must begin the chapter after the previous section's chapter, and the next numbered paragraph must be a child (for example `7.1` after `7`). When space replaces the tab, the next numbered paragraph must be a child or the next sibling of either the heading or one of its ancestors (for example `11.3.2` after `11.3.1.7`). Requiring a child in this case would miss leaf clauses such as 38.104 §11.3.1.7. Numbers ending in a dot, such as `7.` and `7.1.` followed by a tab, belong to numbered lists. The test procedure steps in RAN5 38.533 and 38.521-1 would otherwise satisfy the sequence and child checks. This rule skips TH, TF, and toc styles.
- **Captions and prose in heading styles.** `heading_styled_role` in `scripts/tsg/RAN/formal/common/docx_text.py` uses `docx_text.not_heading` to filter paragraphs with a heading style in `HEADING_LEVEL_MAP` that do not begin a section. It classifies a colon-delimited table caption (such as Table 6.6.5.5.2-1) as `TH`, a figure caption as `TF`, and everything else as `Normal`. No table or figure changed in the recorded RAN1 parse.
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

### Input

```text
# Store each release's final version in its own directory.
# Files directly inside the spec directory are outside this layout.
data/corpus/tsg/RAN/formal/TS/RAN1/source/{spec_number}/{release}/{filename}.docx
  Example: data/corpus/tsg/RAN/formal/TS/RAN1/source/38.211/Rel-15/38211-fa0.docx
data/corpus/tsg/RAN/formal/TS/RAN1/derived/{spec_number}/{release}/{filename}.docx
  # Candidates converted from DOC
```

Release scope comes from the `source` directory. For each release, look for DOCX candidates in both `source` and `derived`. When both slots have the same filename, prefer `source`.

The eight specifications are 38.201, 38.202, 38.211, 38.212, 38.213, 38.214, 38.215, and 38.291. Read the release from the `{release}` directory and the version from the cover with `ts_cover_metadata.cover_version()`. 38.291 occurs only in Rel-19, so the total is 36 pairs (seven specifications across five releases and one additional pair for 38.291).

> Follow the [shared TS body selection rules](../../../../build/standards/extraction_policy.md#ts-body-parts) for choosing versions and parts. `find_body_parts` calls the shared `body_parts`. The tables and notes here record the selected inputs, parts, and parser results for this WG.

### Output

```text
# Release-aware: one file per specification/release. Spec numbers include dots.
ontology/output/tsg/RAN/formal/parsed_ts/RAN1/
├── ts_38.201_Rel-15.json … ts_38.201_Rel-19.json
├── ts_38.211_Rel-15.json … ts_38.211_Rel-19.json
├── …  (7 specs × Rel-15–19) + ts_38.291_Rel-19.json
└── parse_summary_release.json   # Totals for all 36 pairs
# 36 parsed JSON files: seven each for Rel-15 through Rel-18 and eight for Rel-19.
```

### Results

`total` in `parse_summary_release.json` aggregates the 36 pairs.

- Specification/release pairs: 36 (eight specifications); `skipped_spec_releases` lists the 35 candidate pairs without a selected body.
- Section: 3,949
- TSTable: 2,376
- TSFigure: 50
- Void sections: 37 (`void_sections`)
- Section references: 5,613 (`references`)
- Warnings: 7

Results for the highest release of each specification:

| Spec | Release | Version | Parts | Sections | Tables | Figures | Body file |
|------|---------|---------|------:|---------:|-------:|--------:|-----------|
| 38.201 | Rel-19 | 19.0.0 | 1 | 31 | 0 | 2 | `38201-j00.docx` (derived) |
| 38.202 | Rel-19 | 19.0.0 | 1 | 27 | 8 | 6 | `38202-j00.docx` |
| 38.211 | Rel-19 | 19.3.0 | 1 | 274 | 127 | 2 | `38211-j30.docx` |
| 38.212 | Rel-19 | 19.3.0 | 1 | 176 | 318 | 0 | `38212-j30.docx` |
| 38.213 | Rel-19 | 19.3.0 | 1 | 136 | 81 | 0 | `38213-j30.docx` |
| 38.214 | Rel-19 | 19.3.0 | 1 | 216 | 140 | 0 | `38214-j30.docx` |
| 38.215 | Rel-19 | 19.2.0 | 1 | 76 | 1 | 0 | `38215-j20.docx` |
| 38.291 | Rel-19 | 19.3.0 | 1 | 61 | 5 | 3 | `38291-j30.docx` |
| **Total** | | | **8** | **997** | **680** | **13** | |

> The counts come from `version`, `parts`, `sections`, `tables`, and `figures` under `per_spec_release` in `ontology/output/tsg/RAN/formal/parsed_ts/RAN1/parse_summary_release.json`. Body filenames come from `ts_release_slots.body_parts` run against the corresponding release directory. `(derived)` identifies a converted `.doc` distributed file from the `derived` slot.

## Stage 1-2 — Generate JSON-LD instances

### ID patterns (Spec §6)

| Class | Release-aware pattern | Example |
|-------|-----------------------|---------|
| Section | `{specNumber}-{release}-{sectionNumber}` | `38.214-Rel-15-5.1.3.2` |
| TSTable | `{specNumber}-{release}-T{tableNumber}` | `38.214-Rel-15-T5.1.3.2-1` |
| TSFigure | `{specNumber}-{release}-F{figureNumber}` | `38.214-Rel-15-F5-1` |

### Output files

The release-aware files go under `ontology/output/tsg/RAN/formal/instances/phase-3/RAN1/release-aware/`.

| File | Size | Instances | Contents |
|------|------|-----------|----------|
| `sections.jsonld` | 2,286 KB | 3,949 | Section nodes, hierarchy, and references |
| `ts_tables.jsonld` | 796 KB | 2,376 | TSTable nodes |
| `ts_figures.jsonld` | 16 KB | 50 | TSFigure nodes |
| `spec_extensions.jsonld` | 22 KB | 36 | `hasSection` links from Specs to sections, by specification and release |
| **Total** | **3,119 KB** | **6,411** | |

### JSON-LD context

The following example shows key entries. `canonical_document` adds the schema's relationship and datatype declarations when writing the file.

```json
{
  "@context": {
    "@vocab": "https://w3id.org/spectra#",
    "tdoc": "https://w3id.org/spectra#",
    "belongsToSpec": {"@id": "tdoc:belongsToSpec", "@type": "@id"},
    "specInRelease": {"@id": "tdoc:specInRelease", "@type": "@id"},
    "hasSection": {"@id": "tdoc:hasSection", "@type": "@id"},
    "parentSection": {"@id": "tdoc:parentSection", "@type": "@id"},
    "hasSubSection": {"@id": "tdoc:hasSubSection", "@type": "@id"},
    "referencesSection": {"@id": "tdoc:referencesSection", "@type": "@id"},
    "containsTable": {"@id": "tdoc:containsTable", "@type": "@id"},
    "containsFigure": {"@id": "tdoc:containsFigure", "@type": "@id"}
  }
}
```

> A release-aware Spec has `specInRelease` (for example `tdoc:release/Rel_15`, with an underscore), `specRelease` (for example `"Rel-15"`, a hyphenated string), and `specVersion` (the version of the final document in this release, such as 15.16.0 for 38.214 Rel-15).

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
| `scripts/tsg/RAN/formal/RAN1/phase-3/ts-parser/parse_ts_docx.py` | Parse TS DOCX files. |
| `scripts/tsg/RAN/formal/RAN1/phase-3/ts-parser/generate_ts_jsonld.py` | Generate JSON-LD. |
| `scripts/tsg/RAN/formal/RAN1/phase-3/ts-parser/validate_ts_jsonld.py` | Validate JSON-LD. |

## Run

```bash
# 1. Parse TS DOCX files.
python3 scripts/tsg/RAN/formal/RAN1/phase-3/ts-parser/parse_ts_docx.py

# 2. Generate JSON-LD.
python3 scripts/tsg/RAN/formal/RAN1/phase-3/ts-parser/generate_ts_jsonld.py

# 3. Validate JSON-LD.
python3 scripts/tsg/RAN/formal/RAN1/phase-3/ts-parser/validate_ts_jsonld.py
```

## File locations

```text
# Release-aware sources and outputs
data/corpus/tsg/RAN/formal/TS/RAN1/source/{spec}/{release}/   # Release scope and source DOCX (36 pairs)
data/corpus/tsg/RAN/formal/TS/RAN1/derived/{spec}/{release}/  # Converted body candidates
ontology/output/tsg/RAN/formal/
├── parsed_ts/RAN1/                        # 36 ts_{spec}_{release}.json files and parse_summary_release.json
└── instances/phase-3/RAN1/release-aware/  # sections, ts_tables, ts_figures, and spec_extensions JSON-LD
ontology/schema/tdoc-ontology.ttl           # Schema with release-aware Phase 3 extensions
```

## Change log

| Date | Change |
|------|--------|
| 2026-01-30 | Initial parse: 993 sections, 680 tables, and 13 figures. |
| 2026-01-30 | Detected 929 cross-references. |
| 2026-01-30 | Detected six Void sections. |
| 2026-01-30 | Recorded PASS on all eight JSON-LD checks. |
| 2026-01-31 | Edited the documentation and normalized the Spec §6 ID patterns. |
| 2026-06-10 | Added release-aware IDs, parsing for 36 pairs, release-keyed input and output paths, and `specInRelease` context. Labeled the earlier latest-only counts and completed the Stage 5 Neo4j reload. |
| 2026-10-17 | Corrected cross-document citation parsing with `ts_citation`, then parsed and loaded again. `REFERENCES_SECTION` increased from 4,775 to 5,613, with 895 added and 57 removed. Sections, tables, figures, and hierarchy did not change across 36 structure files. Removed edges had misread citations such as 38.213 §7.1.1 as local. Edges to another TS increased from 1,540 to 1,832. CQ validation passed 53/53. |
