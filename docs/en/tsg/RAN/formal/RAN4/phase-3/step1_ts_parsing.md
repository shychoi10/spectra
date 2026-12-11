# Step-1: TS Parsing

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-3/step1_ts_parsing.md)

## Overview

Extract the Section hierarchy, Table and Figure metadata, and cross-references from release-specific DOCX files for 28 RAN4 TSs (38.1xx and 38.307), covering 106 specification-release combinations and 203 body parts in the recorded build. The parser supports split documents and nonstandard Heading styles used in RAN4.

### Saving and Recovering Parser Results

In addition to atomic replacement of individual files, `parse_ts_docx.py` prepares the per-release parser JSON, the `parse_summary_release.json` file, and the removal of prior results for skipped releases as one batch. If an exception or `KeyboardInterrupt` interrupts publishing, the shared publish function restores the previous contents of any files already changed. Recovery uses the process's exception handling, so after a power failure or forced termination, check the results and summary before rerunning. This batch covers parser JSON only. Subsequent conversion and DB loading have separate checks.

## 🔴 Release-Aware Parsing

These are saved parser results. The parser was not rerun for this documentation review. It works **per specification and release**. The input scope is organized as `data/corpus/tsg/RAN/formal/TS/RAN4/source/{spec}/{release}/`, with converted DOCX files from the matching `derived/{spec}/{release}/` path also eligible. A specification in multiple releases produces one `ts_{spec}_{release}.json` per release (106 combinations across 28 specifications in the recorded results). RAN4 loads Neo4j directly from parser JSON without an intermediate JSON-LD step. `validate_release_integrity.py` therefore checks the parser JSON using R1–R6. See “Release-Aware Output” below, the transition table in the README, and Spec Appendix A.1.3.

**Three levels of DOCX counts**, based on collected files in `data/corpus/tsg/RAN/formal/TS/RAN4/source/{spec}/Rel-*/`:

| Stage | All 106 spec-release combinations | Highest release per specification (28) | Meaning |
|------|------:|------:|------|
| `.docx` files in each release directory | **221** | **62** | Combined count from the `source` and `derived` slots (`ts_release_slots.release_docx`). Excludes 371 release directories with no body DOCX (`skipped_spec_releases`). |
| Body parts selected by `body_parts` | **203** | **58** | The 18 and four exclusions are all covers with filenames ending in `_cover`. The RAN4 `Rel-*` inputs contain no other cover filenames and no revision-marked (`rm`) file paired with a clean (`cl`) version. |
| Merge results | **106** | **28** | For each specification-release combination, merge parts in first-section-number order into one `ts_{spec}_{release}.json` file. |

> The recorded counts were measured by running `ts_release_slots.release_docx` and `body_parts` per `source/{spec}/Rel-*/`. The merge and body part counts match `per_spec_release` in `ontology/output/tsg/RAN/formal/parsed_ts/RAN4/parse_summary_release.json` (106 entries and a sum of 203 for `parts`). All selected body parts came from the `source` slots.

**38.173 and 38.195:** The parser does not have special code or an exclusion list for these two specifications. There is no `Rel-*` directory under `source/38.173/`, which contains only `38173-001.zip` and `R4-1900391 TR38.173 n48 Skeleton .doc`. `ts_release_slots.release_scope` places it under `excluded_specs` with `no Rel-* subdir (legacy/Phase-0 gap)`. For 38.195, the parser reads `38195-j00.docx` alone from `source/38.195/Rel-19/` and gets version 19.0.0 from its cover. It does not read the `RP-260419` files directly under the specification directory (Presentation and the v1.0.0 `_cl` and `_cm` copies, also found under `derived/38.195/`). Within the parser, 38.195 appears only in the `Header 7` comment for the Heading style mapping below and the `find_body_parts` docstring.

## Stages

| Stage | Task | Status |
|-------|------|------|
| 1-1 | Scan files and determine the order of split parts. | ✅ Complete |
| 1-2 | Parse Headings and build the Section hierarchy from section numbers. | ✅ Complete |
| 1-3 | Extract Tables, Figures, and References. | ✅ Complete |

## Pipeline

```
data/corpus/tsg/RAN/formal/TS/RAN4/source/{spec}/Rel-{NN}/
(Files directly under the spec directory are not read.)
        │
        ▼
┌────────────────────────────────────────────────────┐
│ 1. Discover release scope (release_scope)           │
│    - Exclude specs without Rel-* folders (38.173)   │
│    - Skip 371 releases without a body              │
│ 2. Select body parts (body_parts)                   │
│    - Exclude _cover and other cover filenames      │
│    - Skip rm when a matching cl exists             │
│ 3. Read specVersion from the cover                  │
│ 4. Parse Sections, Tables, and Figures in each part│
│    - Accept Heading 1–9 and nonstandard variants   │
│    - Share one HeadingSequence                     │
│ 5. Merge parts by first section number             │
│    - 38.133 Rel-18 and Rel-19 have 21 parts each    │
│ 6. Find parents across parts by section number     │
│ 7. Resolve references within the same release      │
└────────────────────────────────────────────────────┘
        │
        ▼
ontology/output/tsg/RAN/formal/parsed_ts/RAN4/
├── ts_{spec}_{release}.json (106)
└── parse_summary_release.json
```

## Merge Order for Split Documents

The examples below use Rel-19 body parts from `body_parts`. Counts vary by release: three parts for 38.101-1 in Rel-15 through Rel-17 and seven in Rel-18 and Rel-19; three for every release of 38.101-3; one for 38.101-4 in Rel-15 and Rel-16 and three in Rel-17 through Rel-19; and four, six, 16, 21, and 21 for 38.133 in Rel-15 through Rel-19 respectively. See `per_spec_release` and `parts` in `parse_summary_release.json`. `parse_spec_release` orders parts by their first section numbers using `secnum_key`, not by filename. For example, the 38.133 part `s10-11` sorts before `s8-8` by filename but after it in the merged document.

**38.101-1** (seven parts):
```
s00-0504 → s0505-0505A02 → s0505A03-0505A03 → s0505B-0505J → s06-06 → s07-XX → sAnnexes
```

**38.101-3** (three parts): `s00-05 → s06-XX → sAnnexes`
**38.101-4** (three parts): `s00-05 → s06-XX → sAnnexes`

**38.133** (21 parts with 68,670 body paragraphs excluding table cells, Rel-19 `38133-j40`):
```
s0-7 → s8-8 → s9-9 → s10-11 → s12-13
→ sA.1-A.3 → sA.4-A.406 → sA.407-A.5 → sA.6-A.605 → sA.606-A.611
→ sA.7-A.704 → sA.705-A.705 → sA.706-A.711 → sA.8-A.9
→ sA.10-A.10 → sA.11-A.12 → sA.13-A.14 → sA.15-A.16 → sA.17-A.18
→ sA.19-A.XX → sB.1-XX
```

**Across parts.** All parts of the specification and release share one `HeadingSequence` in document order. `build_hierarchy` assigns parents after reading them all, so a Section from an earlier part can be the parent of a Section from a later part.

**Finding parents.** Use the closest existing ancestor by section number. For example, look for the parent of `4.2.1.7` in order from `4.2.1` to `4.2` to `4`. When the same number occurs several times, choose the nearest preceding occurrence or the first following occurrence if none precedes it. Source documents can use different heading styles for Sections at the same depth, so heading style level does not establish parentage. The parser falls back to its level stack only for headings outside the numbering grammar and Sections with no numbered ancestor. The canonical implementation is `build_hierarchy` in `scripts/tsg/RAN/formal/common/ts_section_number.py`. It recomputes `level` from tree depth once parents are assigned: one without a parent and one more than the parent otherwise. A Heading 1 paragraph for annex section `A.1` therefore becomes level 2 under `A`. The style-to-level mapping below applies before parent selection.

**Recovering numbers.** When a typo or missing space makes a heading fail the numbering grammar, create a Section only if document order supports the number as the next position. Log `Recovered section number`. Otherwise, log `Invalid section number` and do not create a Section. See `HeadingSequence.recover` in the same module.

**Headings styled as body text.** A paragraph without a heading style (often `Normal`) can become a Section when it has the form `number<tab>title` and document order supports the number as the next position (`Promoted non-heading paragraph`). Two ambiguous cases additionally look at the first numbered paragraph that follows. For a single-component number, it must be the chapter after the previous section's chapter and its successor must be its child, such as `7.1` after `7`. For example, in 38.115-1 the Chapter 7 heading and subsections use Normal. For a space instead of a tab between number and title, the successor must be a child or the next sibling of the number or one of its ancestors, such as `11.3.2` following `11.3.1.7`. The SCell activation section `A.10.3.3.1` in 38.133 is one example of a space-delimited heading. Requiring a child would miss leaf sections such as `11.3.1.7` in 38.104. A number ending with a period, such as `7.<tab>…` or `7.1.<tab>…`, starts a numbered list rather than a section; test steps in RAN5 TS 38.533 and 38.521-1 otherwise meet both sequence and child conditions. If a parent is missed, tab-delimited children can also be lost because their sequence is broken. TH, TF, and toc styles are not eligible. See `HeadingSequence.promote` in the shared module.

**Captions and other text styled as headings.** A paragraph in a heading style (`HEADING_LEVEL_MAP`) that cannot be a Section (`docx_text.not_heading`) is not promoted. Read colon-form table captions such as `Table 6.6.5.5.2-1: …` as `TH` and figure captions as `TF`, attaching them to their table or figure. Read other text as body `Normal`. See the canonical `heading_styled_role` in `scripts/tsg/RAN/formal/common/docx_text.py`. This rule found five additional RAN4 tables in the recorded comparison: 38.176-1 Rel-19 `6.6.5.5.2-1`, 38.174 Rel-17 through Rel-19 `7.2.2-2`, and 38.133 Rel-16 `A.5.7.9.1.2-1`. Section structure stayed unchanged.

> Apply this rule only to heading-style paragraphs. Applying it everywhere would turn number-only `TH` paragraphs without a colon, such as 38.212 `Table 4.1-1`, into body text and lose their tables.

**Annex headings.** In Heading 8 or 9, parse an annex header such as `Annex A (informative): Change history` into its annex letter and title, or apply the usual number grammar (`A.1<tab>title` becomes subsection `A.1`). If neither applies, do not create a Section by splitting text and treating the first two characters, such as `Ex`, as a section number. When a header such as `Annex G (normative):` has no title, move the next paragraph into the title if it is title text and exclude it from the body (`Annex title from next paragraph`). Leave it in place if it is a numbered paragraph, an annex header, or TH, TF, or toc style. Use the recovered title to check whether the annex is excluded as Change History or References. In 38.101-1 Rel-15/16 Annex G and 38.115-2 Rel-19 Annex J, titles are on the next line. In 38.174 Annex F, a subsection immediately follows the header, so the title remains empty. See `split_annex_heading` and `HeadingSequence.take_annex_title`.

**Numbered paragraphs that are not promoted.** If document order does not establish a section, keep the paragraph as text. (1) `X.1` through `X.n` in 38.115-1/2, 38.141-1/2, 38.176-1/2, 38.181, and 38.195 are templates for writing test clauses rather than numbered sections. (2) When a number appears twice, reject its second occurrence (38.115-2 Rel-18/19 `6.9.2.2A.1.1` and 38.133 Rel-18 `A.7.5.13.4.1.3`). (3) A numbering mistake in the preceding heading prevents recovery of 38.133 Rel-18/19 `A.17.6.4`: the previous heading reads `A.7.6.3.3.3` rather than `A.17.6.3.4.3`. (4) 38.101-4 Rel-16 `B.5` and `B.5.1` appear after the Annex C header. Do not guess corrections to source numbering.

**Table and Figure ownership.** Attach a table or figure to the Section that actually contains its caption (`enclosing_section_id`). Captions can use table or figure numbers that differ from their Section. Use the caption's number as a fallback only when no Section precedes the caption.

**Duplicate headings.** If a heading repeats an existing number, log `Duplicate section ID` and attach the following body text, tables, and figures to the Section already created for that number. Do not discard the content or attach it to the Section immediately before the repeated heading. The parser uses `section_by_id` for this, including when a number repeats across split parts.

> The [shared TS body selection contract](../../../../build/standards/extraction_policy.md#ts-body-parts) defines release and body part selection. `find_body_parts` calls the shared `body_parts` implementation. This page records the actual inputs, split document layouts, and parser results for RAN4.

## Heading Style Mapping

| Style | level | Notes |
|--------|-------|-----|
| Heading 1–9 | 1–9 | Standard styles. |
| H6 | 6 | 38.106, 38.133, 38.141-2, 38.174, 38.176-1/2 |
| Heading 8 | 1 | Top-level annex. |
| Heading 9 | 2 | Annex subsection. |
| Heading 3.Underrubrik2.H3 | 3 | 38.101-3, 38.115-2 |
| Heading 2.Head2A.2 | 2 | 38.101-3, 38.133 |
| Header 5 | 5 | 38.101-5 (nonstandard). |
| Header 6 | 6 | 38.133 (nonstandard). |
| Header 7 | 7 | 38.195 (nonstandard). |

**Excluded from the initial Heading mapping:** TH, TF, NO, B1/B2/B3, EW/EQ/EX, FP, toc 1–8, Normal, Guidance.

## Extracting specVersion

| TS | Body filename version code | Extracted version |
|----|---------|------|
| 38.101-1 | j50 | 19.5.0 |
| 38.101-3 | j50 | 19.5.0 |
| 38.101-4 | j22 | 19.2.2 |
| 38.133 | j40 | 19.4.0 |
| 38.195 | j00 | 19.0.0 |
| Others | j00 through j40 | 19.0.0 through 19.4.0 |

**Reading the version.** Use the cover text `3GPP TS NN.NNN V x.y.z` rather than decoding the filename (`cover_version` in `scripts/tsg/RAN/formal/common/phase-0/ts_cover_metadata.py`). `_find_doc` in the same module selects the cover. It prefers a filename ending in `_cover`, then one without `_`, then the first file if neither exists. The table shows `version` values from `parse_summary_release.json` for the highest release per specification (Rel-19 for all 28). The three characters in a filename version code correspond to major, minor, and patch, so j22 corresponds to 19.2.2.

## Changes to Section Number Recognition

The pattern was updated to accept the nonstandard Section numbers found while parsing.

- `12A` (uppercase letter suffix)
- `F10.1` (mixed letter and numeric components)
- `A.3.3.2-1` (contains a hyphen)
- `A19.x` (consecutive digits)
- Headings with spaces or a trailing period (`.`)

## Cross-References

- **Cross-references.** The five WG parsers share the rules in `scripts/tsg/RAN/formal/common/ts_citation.py`. Extract every citation to another document first, then read references to sections in the current document (including `clause`, `subclause`, `Section`, plural forms, and `Annex`) from the remaining text. A reference becomes a relationship only when the other document is in scope and its section exists in the same release. Ignore Change History table cells.
  - Missing a citation to another document can resolve the number to a **section with the same number in the current document**. This makes a wrong relationship rather than a missing one, so a count alone does not detect it. After a change, check samples of added and removed relationships against the source.
  - A comma or opening parenthesis can separate a document identifier from the section introducer, as in `TS 38.213 [13] (clauses 9 and 10)`. If the parser cannot cross the parenthesis, an IE section in 38.331 may incorrectly refer to its own sections 9 and 10.
  - A bibliography number can immediately follow the section number without `of`, as in `Annex A.3.3 [15]` or `clause 6.2.3G [4]`. If not extracted as a citation to another document, `A.3.3` in document [15] could resolve to the current document's `A.3.3`. Read this form last, after references with an explicit document identifier such as `TS 38.213 clause 7.7.1 [6]`.
  - Recognize letter suffixes (`5.3B.1.2`), underscore variants (`6.2.2_1.3`), dash suffixes (`4.2-1`), and trailing single-letter components (`9.A`). Missing the last component can break a chain such as `clause 9.A, clause 9.1.5` and send its next number back to the current document. For non-existing suffixes or end components such as table number `4.2-1`, placeholder `8.2.X`, and typo `9.2.A`, try the section number with the unsupported suffix removed rather than guessing another target.
  - A list or range, such as `clauses 5, 6 and 7`, `7.5.2/7.6.2`, or `4 through 6`, targets one document throughout. Expand ranges to include intervening Sections. Between the number and `of/in document`, skip only a parenthesized section title or a table number.
  - Match whitespace and conjunctions in just one position in each regex branch. If two positions can consume the same whitespace, the number of paths doubles with every conjunction when a long list fails to match, which can stall the parser.

## Results by TS

Parser results for the highest release of each of the 28 TSs:

| Spec | Release | Version | Parts | Sections | Tables | Figures | Body file |
|------|---------|------|-------:|-----:|---:|----:|-----------|
| 38.101-1 | Rel-19 | 19.5.0 | 7 | 1,375 | 883 | 65 | `38101-1-j50_s00-0504.docx` and 6 more |
| 38.101-2 | Rel-19 | 19.4.0 | 1 | 575 | 309 | 26 | `38101-2-j40.docx` |
| 38.101-3 | Rel-19 | 19.5.0 | 3 | 683 | 211 | 12 | `38101-3-j50_s00-05.docx` and 2 more |
| 38.101-4 | Rel-19 | 19.2.2 | 3 | 797 | 1,031 | 23 | `38101-4-j22_s00-05.docx` and 2 more |
| 38.101-5 | Rel-19 | 19.4.0 | 1 | 379 | 295 | 28 | `38101-5-j40.docx` |
| 38.104 | Rel-19 | 19.4.0 | 1 | 818 | 636 | 31 | `38104-j40.docx` |
| 38.106 | Rel-19 | 19.4.0 | 1 | 689 | 266 | 23 | `38106-j40.docx` |
| 38.108 | Rel-19 | 19.4.0 | 1 | 387 | 195 | 9 | `38108-j40.docx` |
| 38.113 | Rel-19 | 19.2.0 | 1 | 94 | 21 | 5 | `38113-j20.docx` |
| 38.114 | Rel-19 | 19.0.0 | 1 | 84 | 11 | 10 | `38114-j00.docx` |
| 38.115-1 | Rel-19 | 19.4.0 | 1 | 459 | 117 | 15 | `38115-1-j40.docx` |
| 38.115-2 | Rel-19 | 19.2.0 | 1 | 401 | 92 | 18 | `38115-2-j20.docx` |
| 38.124 | Rel-19 | 19.0.0 | 1 | 80 | 7 | 0 | `38124-j00.docx` |
| 38.133 | Rel-19 | 19.4.0 | 21 | 11,108 | 7,130 | 231 | `38133-j40_s0-7.docx` and 20 more |
| 38.141-1 | Rel-19 | 19.4.0 | 1 | 943 | 514 | 72 | `38141-1-j40.docx` |
| 38.141-2 | Rel-19 | 19.4.0 | 1 | 1,119 | 624 | 68 | `38141-2-j40.docx` |
| 38.151 | Rel-19 | 19.1.0 | 1 | 83 | 65 | 43 | `38151-j10.docx` |
| 38.161 | Rel-19 | 19.3.0 | 1 | 131 | 34 | 17 | `38161-j30.docx` |
| 38.171 | Rel-19 | 19.1.0 | 1 | 87 | 57 | 2 | `38171-j10.docx` |
| 38.174 | Rel-19 | 19.2.0 | 1 | 1,111 | 584 | 38 | `38174-j20.docx` |
| 38.175 | Rel-19 | 19.0.0 | 1 | 84 | 12 | 4 | `38175-j00.docx` |
| 38.176-1 | Rel-19 | 19.2.0 | 1 | 660 | 219 | 33 | `38176-1-j20.docx` |
| 38.176-2 | Rel-19 | 19.4.0 | 1 | 802 | 354 | 40 | `38176-2-j40.docx` |
| 38.181 | Rel-19 | 19.3.0 | 1 | 798 | 309 | 43 | `38181-j30.docx` |
| 38.191 | Rel-19 | 19.2.0 | 1 | 87 | 25 | 5 | `38191-j20.docx` |
| 38.194 | Rel-19 | 19.2.0 | 1 | 113 | 31 | 3 | `38194-j20.docx` |
| 38.195 | Rel-19 | 19.0.0 | 1 | 246 | 34 | 5 | `38195-j00.docx` |
| 38.307 | Rel-19 | 19.4.0 | 1 | 87 | 84 | 0 | `38307-j40.docx` |
| **Total** | | | **58** | **24,280** | **14,150** | **869** | |

> The counts come from the `version`, `parts`, `sections`, `tables`, and `figures` fields of the highest release per specification in `per_spec_release` in `ontology/output/tsg/RAN/formal/parsed_ts/RAN4/parse_summary_release.json`. The body filenames were obtained by running `ts_release_slots.body_parts` on those release directories.

Totals for all 106 specification-release combinations (`total` in `parse_summary_release.json`):

| Item | Count | `total` key |
|------|-----|-----------|
| Specification-release combinations | 106 | `spec_releases` |
| Specifications | 28 | `specs` |
| Section | 77,895 | `sections` |
| TSTable | 45,389 | `tables` |
| TSFigure | 3,042 | `figures` |
| Void Section | 2,077 | `void_sections` |
| Section references | 61,629 | `references` |
| TS references | 8,864 | `references_spec` |
| Warnings | 1,566 | `warnings` |

## Warnings

The recorded release-aware parse produced 1,566 nonblocking warnings, counted in `warnings` across 106 `ts_*_Rel-*.json` files.

| Type | Count | Handling |
|------|----|------|
| Promoted non-heading paragraph | 1,182 | Recognized a paragraph without a heading style as a Section, based on numbering and document order. See “Headings styled as body text” above. |
| Duplicate table ID | 257 | When the same table number recurs, append a suffix and keep each table separate. |
| Duplicate section ID | 101 | Attach the following body text, tables, and figures to the Section originally created for this number. See “Duplicate headings” above. |
| Duplicate figure ID | 14 | Keep each figure separate with the same approach as duplicate table IDs. |
| Recovered section number | 9 | Recovery from document order for a heading rejected by the numbering grammar. See “Recovering numbers” above. For example, corrected `6.5.A.2.2.4` to `6.5A.2.2.4` in 38.101-1 and recovered `A.7.7` after a body sentence in 38.133 Rel-19. |
| Annex title from next paragraph | 3 | Used the next paragraph after the annex header as its title. See “Annex headings” above. The instances were Annex G in 38.101-1 Rel-15 and Rel-16 and Annex J in 38.115-2 Rel-19. |

There were zero `Invalid section number` warnings for unrecoverable headings and zero tables without a containing Section. `Table 14.5.1.7.2-4` in 38.133 Rel-18 and Rel-19 lacks an annex letter in its table number but attaches to annex section `A.14.5.1.7.2`.

A duplicate caption marker, such as in `Table Table A.7.6.11.1.1-4`, is collapsed to one occurrence. The first number token must start with a digit or an annex letter, so the second caption word does not become the number. The six captions of this kind were linked to their Sections without warnings.

The 118 warnings below are from before the redesign, when the parser handled the latest release only. That parser discarded content after 33 duplicate section headings, so those warnings were not harmless.

| Type | Count | Cause |
|------|----|------|
| duplicate table | 74 | Table repeated at a split-file boundary or table number reused. |
| duplicate section | 33 | Duplicate number, including annex cases. |
| duplicate figure | 5 | Repeated figure caption. |
| invalid format | 4 | Parseable but nonstandard number format. |
| "Table Table" | 2 | Invalid duplicate caption prefix. |

## Script and Usage

```bash
# Parse TS DOCX (203 body parts from 106 spec-release combinations into 106 ts_{spec}_{release}.json files).
python scripts/tsg/RAN/formal/RAN4/phase-3/ts-parser/parse_ts_docx.py
```

**Recorded results:** `parse_summary_release.json` contains results for 106 specification-release combinations across 28 specifications, including 21 body parts and 11,108 Sections for 38.133 Rel-19.

## Input and Output Paths

🔴 **Release-aware (current):** Input scope uses `data/corpus/tsg/RAN/formal/TS/RAN4/source/{spec}/{release}/`. The corresponding `derived/{spec}/{release}/` conversion files are also eligible. The parser produces one file **per specification and release**.

```
Input (release-aware): data/corpus/tsg/RAN/formal/TS/RAN4/{source,derived}/{spec}/{release}/*.docx (release scope from source, with split parts merged)
Output (release-aware): ontology/output/tsg/RAN/formal/parsed_ts/RAN4/ts_{spec}_{release}.json + parse_summary_release.json
```

## Release-Aware Output

The filename `ts_{spec}_{release}.json` includes the release key and preserves periods and hyphens in specification numbers. Each specification produces one file per release (106 specification-release combinations in the recorded scope).

```
ontology/output/tsg/RAN/formal/parsed_ts/RAN4/
├── ts_38.133_Rel-15.json … ts_38.133_Rel-19.json       # RRM (large inputs, up to 21 merged body parts)
├── ts_38.101-1_Rel-15.json … ts_38.101-1_Rel-19.json   # UE RF FR1 (hyphenated specification number)
├── ts_38.104_Rel-15.json … ts_38.104_Rel-19.json       # BS RF
├── ts_38.141-2_Rel-15.json … ts_38.141-2_Rel-19.json   # BS conformance
├── …                          # One file per specification and release (106 total)
└── parse_summary_release.json # Release-aware summary
```

> There are 28 specifications overall, but not every specification exists in every release. Many RF specifications were added in Rel-17 or later. The distribution is Rel-15: 12, Rel-16: 16, Rel-17: 25, Rel-18: 25, and Rel-19: 28, for **106 specification-release combinations**. Of the 29 38.xxx specification directories under `source/`, **38.173 is excluded** (`excluded_specs`). `source/38.173/` has no `Rel-*` directory and contains only `R4-1900391 TR38.173 n48 Skeleton .doc` and `38173-001.zip`. The filename identifies a draft skeleton for TR 38.173, which is outside per-release parsing. The release-aware baseline therefore covers 28 specifications.
>
> Section counts by release for 38.133 are Rel-15: **1,793**, Rel-16: **4,114**, Rel-17: **7,046**, Rel-18: **9,545**, and Rel-19: **11,108** (see `sections` in `per_spec_release` in `parse_summary_release.json`). Rel-18 and Rel-19 each merge **21 body DOCX parts**, plus one cover, with no ID collisions.

### Release-Aware ID Format

| Class | Pattern | Example |
|--------|------|------|
| Section | `{specNumber}-{release}-{sectionNumber}` | `38.133-Rel-18-9.2.1` |
| Section (hyphenated specification) | `{specNumber}-{release}-{sectionNumber}` | `38.101-1-Rel-15-6.2.4` (spec=`38.101-1`, release=`Rel-15`) |
| TSTable | `{specNumber}-{release}-T{tableNumber}` | `38.133-Rel-18-T9.2-1` |
| TSFigure | `{specNumber}-{release}-F{figureNumber}` | `38.133-Rel-18-F9.2-1` |

> 🔴 **Do not split on a generic hyphen.** RAN4 uses hyphenated specification numbers such as `38.101-1`. In sectionId, identify the release token using `-Rel-NN-`, which distinguishes it from the hyphen in the specification number. For example, `38.101-1-Rel-15-6.2.4` is spec `38.101-1`, release `Rel-15`, and sectionNumber `6.2.4`.

### Release Integrity Check (R1–R6, Parser JSON)

RAN4 has no intermediate JSON-LD, so `scripts/tsg/RAN/formal/RAN4/phase-3/ts-parser/validate_release_integrity.py` checks all release keys in the **parser JSON** against R1–R6. All 106 specification-release combinations across 28 specifications recorded a **PASS**, with no cross-release contamination or reference leakage. The 9,018 cross-specification section references are from the reparse recorded in the [change history](#change-history). Check release consistency against the R6 target and fallback rules and the corresponding run report.

```bash
# Parse with release awareness.
python scripts/tsg/RAN/formal/RAN4/phase-3/ts-parser/parse_ts_docx.py

# Check parser JSON release integrity (R1–R6).
python scripts/tsg/RAN/formal/RAN4/phase-3/ts-parser/validate_release_integrity.py
```

## Related Documents

- [Phase 3 overview](README.md)
- [Step 2: Neo4j loading](step2_neo4j_loading.md)
- [Step 3: CQ validation](step3_validation.md)
- [TS Structure Ontology Spec and deployment ontology guide](../../../../../common/process/internal_ontology_guide.md) ([formal schema](../../../../../../../ontology/schema/tdoc-ontology.ttl))

## Change History

| Date | Change |
|------|----------|
| 2026-06-10 | Switched to release-aware parsing of the final version per release, using parser JSON directly as the source of truth. Added release tokens to sectionId, split Spec nodes by specification and release, added specInRelease and specRelease, and added validate_release_integrity.py. Deferred reloading Neo4j. |
| 2026-09-24 | Revised caption numbering. Restricted the first token to a number or annex letter and folded duplicate markers such as `Table Table` into one. Reparsed and reloaded. Warnings decreased from 388 to 382 and CONTAINS_TABLE increased from 45,381 to 45,387, with two of 45,389 TSTables still unlinked because the source lacks a section for `T14.5.1.7.2-4`. No figures were unlinked. |
| 2026-10-17 | Corrected cross-document citation parsing in `ts_citation` for parentheses between the citation introducer and the document number, bibliography indices after section numbers, trailing letters, lists, and ranges. Reparsed and reloaded. REFERENCES_SECTION grew from 40,164 to 61,629 (21,650 additions and 185 removals). The removed links had assigned sections cited by another document's bibliography entry to the current TS. REFERENCES_SPEC grew from 6,482 to 8,864. Sections, tables, figures, and hierarchy were unchanged across all 107 structure files. Section relationships to other TS documents increased from 6,418 to 9,018. There were no relationships across releases. All 49 CQs passed. |
