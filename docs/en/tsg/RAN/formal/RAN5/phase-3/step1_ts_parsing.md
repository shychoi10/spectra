# Step 1: TS parsing and JSON generation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-3/step1_ts_parsing.md)

## Overview

The parser reads 15 RAN5 technical specifications in the 38.5xx series by release, covering 66 specification–release combinations and 141 DOCX body parts. It extracts the section hierarchy, table and figure metadata, and references to clauses, annexes, and other specifications. It writes one JSON file per combination and an aggregate summary. The same parser handles the duplicated headings in RAN5's `toc N` styles, files split into up to 11 body parts, and the large section sets in specifications containing conformance test tables. The counts and times below describe the recorded input set.

### Publishing and recovering parser output

In addition to replacing individual files atomically, `parse_ts_docx.py` publishes the per-release JSON files, `parse_summary_release.json`, and removal of stale files for skipped releases as a batch. If an exception or `KeyboardInterrupt` occurs during publication, the shared publishing function restores files already changed. This relies on the process handling the interruption. After a power failure or forced termination, check the output and summary, then rerun the parser. The batch covers the parser JSON only. Later transformation and database loading have their own checks.

## Stages

| Stage | Operation | Status |
|-------|-----------|--------|
| 1-1 | Collect TS documents (15 TS, 66 specification–release combinations) | Complete |
| 1-2 | Merge split files (6 TS, 13 specification–release combinations) | Complete |
| 1-3 | Filter `toc N` paragraphs and parse headings | Complete |
| 1-4 | Build the section hierarchy using numbered ancestors | Complete |
| 1-5 | Extract table and figure captions (TH/TF) | Complete |
| 1-6 | Identify void sections | Complete |
| 1-7 | Extract clause, annex, and TS references | Complete |
| 1-8 | Write one JSON file per combination and an aggregate summary | Complete |

## Pipeline

```
TS DOCX (15 specifications by release)
        │
        ▼
┌────────────────────────────────────────────────────────────────┐
│ 1. Collect Rel-* directories and exclude _cover from the body  │
│ 2. Merge parts for 6 TS in first-section order                  │
│ 3. Skip toc N and read Heading N (RAN5-specific handling)       │
│ 4. Build hierarchy using numbered ancestors                   │
│ 5. Extract table and figure captions in TH/TF styles           │
│ 6. Mark sections whose body contains only "Void"                │
│ 7. Extract references to clauses, annexes, and specifications   │
└────────────────────────────────────────────────────────────────┘
        │
        ▼
ontology/output/tsg/RAN/formal/parsed_ts/RAN5/
├── ts_{spec}_{Rel-NN}.json (66 specification–release combinations)
└── parse_summary_release.json
```

## Stage 1-1: Collect TS documents

Scan `data/corpus/tsg/RAN/formal/TS/RAN5/source/{spec_number}/Rel-NN/` by release. The published files live in `source`, and conversions of releases published as `.doc` files live in `derived`. All five working groups use the rules in `scripts/tsg/RAN/formal/common/phase-0/ts_release_slots.py` to read both locations.

- A cover DOCX whose name ends in `_cover` has only the contents and foreword. Exclude it from the body parts, but use it to read `specVersion` through `ts_cover_metadata._find_doc`. Use the shared selection rules below for other cover filenames.
- A specification without a `Rel-*` subdirectory goes into `excluded_specs` (0 in this run).
- A specification–release combination without a DOCX body goes into `skipped_spec_releases` (117 in this run).

The collection contained 15 TS, 66 specification–release combinations, and 141 DOCX body parts.

> Body versions and parts are selected under the [shared TS body selection contract](../../../../build/standards/extraction_policy.md#ts-body-parts). The `find_body_parts` function calls the shared `body_parts` function. The following sections describe this working group's inputs, split file layout, and parser results.

## Stage 1-2: Merge split files

Number of body parts for specifications with split releases, excluding covers:

| TS | Rel-17 | Rel-18 | Rel-19 |
|----|-------:|-------:|-------:|
| 38.508-1 | 1 | 5 | 5 |
| 38.521-1 | 1 | 7 | 7 |
| 38.521-2 | 1 | 4 | 4 |
| 38.521-4 | 1 | 3 | 3 |
| 38.523-1 | 8 | 11 | 11 |
| 38.533 | 1 | 10 | 10 |

Rel-15 and Rel-16 have one part per specification.

Parse each part separately while sharing the sets of section, table, and figure IDs across the specification and release. Sort the parsed parts by their first section number using natural ordering, with the body before annexes, and concatenate them.

A heading can repeat at a file boundary. Stage 1-4 counts it as a duplicate section ID and attaches the following text, tables, and figures to the first section with that number.

## Stage 1-3: Filter toc N paragraphs and parse headings (RAN5-specific)

### Filter toc N paragraphs

At the front of a RAN5 TS, Word inserts an automatic table of contents using styles `toc 1` through `toc 8`. Those paragraphs have the same text as the corresponding `Heading N` body paragraphs. Treating both styles as headings would create every section twice.

The parser skips all eight TOC styles:

```
if paragraph.style.name.lower().startswith("toc "):
    continue   # Skip toc 1 through toc 8
```

### Parse headings and remap nonstandard styles

| Original style | Initial level after remapping | Notes |
|----------------|-------------------------------|-------|
| `Heading 1` through `Heading 7` | 1 through 7 | Standard styles |
| `Heading 8` | 1 | Top-level annex style |
| `Heading 3 Specs` (7) | 3 | Nonstandard variant |
| `Heading 2.Head2A.2` (2) | 2 | Nonstandard variant |
| `H6` | 6 | Nested headings in conformance tests |

The recorded input set used `Heading 7` 111 times. That 7 is the Word style number. After linking parents, the deepest tree level in the reported output is 10.

All five working groups use `split_heading` from `scripts/tsg/RAN/formal/common/ts_section_number.py` to extract decimal numbers such as `5.1.3.2` and annex numbers such as `A` or `A.1.2`. Its `normalize` function removes typesetting artifacts including a leading comma or a trailing hyphen after a letter or digit. The parser records `Invalid section number` and creates no section when the number fails the grammar.

## Stage 1-4: Build the section hierarchy

Use the closest existing numbered ancestor as the parent. For `7.1.3.2.1`, try `7.1.3.2`, `7.1.3`, `7.1`, then `7`. If the same ancestor number occurs several times, take the nearest preceding occurrence, or the first following occurrence if there is none before the child. A Word style level does not establish the parent because sections at the same depth can use different styles. Use the level stack only for unnumbered headings or sections with no numbered ancestor. Assign parents after reading all parts for a specification and release using `build_hierarchy` in `scripts/tsg/RAN/formal/common/ts_section_number.py`. Recalculate `level` as tree depth: 1 for a root and the parent's level plus 1 otherwise. For example, a paragraph in the `Heading 1` style numbered `A.1` ends up at level 2 under `A`. The style table above describes initial values.

- **Recover a number.** Accept a malformed heading number, such as a typo or missing space after the number, only when adjacent numbered paragraphs place it at the next expected position. This produces `Recovered section number` through the shared `HeadingSequence.recover`.
- **Promote a body paragraph to a heading.** A non-heading paragraph, usually `Normal`, with a number, a tab, and a title becomes a section if the surrounding numbering confirms that it is next. This produces `Promoted non-heading paragraph` through the shared `HeadingSequence.promote`. For two cases, the first subsequent numbered paragraph must provide another check. A single-component number must be the chapter after the preceding section's chapter, and the evidence must be a child, such as `7.1` after `7`. For a space-delimited number and title, the evidence must be a child or the next sibling of the number or one of its ancestors, such as `11.3.2` after `11.3.1.7`. Accepting only child evidence would omit a leaf clause such as 38.104 clause 11.3.1.7. A trailing dot in a number such as `7.<TAB>…` or `7.1.<TAB>…` denotes a numbered list, not a section. Some test procedure steps in RAN5's 38.533 and 38.521-1 satisfy both the ordering and child checks. Skip TH, TF, and TOC paragraphs.
- **Recognize captions and prose in heading styles.** A paragraph in `HEADING_LEVEL_MAP` that fails the heading check in `docx_text.not_heading` does not become a section. Treat a caption with a colon, such as `Table 6.6.5.5.2-1: …`, as `TH` for a table or `TF` for a figure and attach it to the item. Read other such paragraphs as `Normal` body text. The shared helper is `heading_styled_role` in `scripts/tsg/RAN/formal/common/docx_text.py`. The recorded RAN5 run reclassified no tables or figures under this rule.
  - Apply this check only to heading styles. Applying it to every paragraph would reclassify a `TH` caption with a bare number and no colon, such as `Table 4.1-1` in 38.212, as body text and drop the table.
- **Read annex headings.** For paragraphs in annex styles `Heading 8` or `Heading 9`, read a heading such as `Annex A (informative): Change history` as an annex letter and title. Otherwise use the ordinary numbering grammar. For example, `A.1<TAB>Title` is a subsection. Where neither pattern matches, create no section. For example, do not truncate a prose heading to two characters and use `Ex` as its number. If the paragraph ends after `Annex G (normative):`, take the next paragraph as its title only if that paragraph qualifies as a title, and remove it from the body. This produces `Annex title from next paragraph`. Do not take a numbered paragraph, annex heading, or TH, TF, or TOC paragraph as the title. Use the recovered title to exclude sections such as Change history and References. The shared helpers are `split_annex_heading` and `HeadingSequence.take_annex_title`.
- Level 1 sections have no parent and link directly to the specification through `hasSection`.
- Level 2 and deeper sections have relationships in both directions, `parentSection` and `hasSubSection`.
- `Heading 8` starts at level 1. The number hierarchy assigns the final parent and depth, distinguishing the annex root `A` from its child `A.1`.
- **Handle duplicate headings.** A repeated number produces `Duplicate section ID`. Use `section_by_id` to attach the subsequent text, tables, and figures to the existing section with that number, instead of attaching them to the previous section or discarding them.

Across the 66 specification–release combinations, counts by level were 717 at level 1, 2,247 at level 2, 5,720 at level 3, 12,196 at level 4, 25,143 at level 5, 24,392 at level 6, 11,427 at level 7, 2,109 at level 8, 90 at level 9, and 62 at level 10, for a total of 84,103.

## Stage 1-5: Extract tables and figures

### Table caption style

Parse captions such as `Table N.M.L-K: {caption}` from paragraphs with the `TH` (Table Header) style.

- `tableNumber` is `N.M.L-K`.
- `caption` is the text after the colon.
- The containing section is where the caption appears, identified by `enclosing_section_id`. A table number can differ from the surrounding section number, so use the table number only when no section precedes the caption. First look for the section portion of the number, `N.M.L`, then try its ancestors one component at a time. Use the same rule for figures.

### Figure caption style

Parse captions such as `Figure N.M-K: {caption}` from paragraphs with the `TF` (Table Figure) style.

### Results

- 59,488 `TSTable` records, averaging 0.71 per section.
- 2,151 `TSFigure` records.

38.523-1 contributes 22,393 tables and 38.533 contributes 17,768, together accounting for 40,161 tables (67.5% of the total). These tables specify conformance test conditions and parameters.

## Stage 1-6: Identify void sections

Set `isVoid: true` when the section body contains only `Void`, ignoring case and allowing whitespace and punctuation. This covers 3GPP sections whose requirement text was removed by a CR while retaining the number.

> For titles, `ts_section_number.is_void_text` matches a whole word. A substring check such as `"void" in title` would also match `musim-AvoidedBandsList` in 38.523-1 clause 8.1.5.10.6, a test clause with three subsections. Fixing this removed one false match each in Rel-18 and Rel-19, changing the count from 754 to 752.

The 752 void sections are concentrated in 38.521-1 (187), 38.523-1 (135), and 38.533 (116), reflecting conformance test cases moved or withdrawn between releases.

> A range heading such as `5 to 7<TAB>Void` or `4.3.1.1.1.9 to 4.3.1.1.1.11<TAB>FFS` reserves or leaves open several numbers. It does not represent a single section. The `split_heading` function returns the entire range as one number, which the number checker rejects with `Invalid section number`. These ranges do not count as void sections or produce one section per number. The recorded output contains 107 such ranges: 81 FFS and 2 Void in 38.508-1, 7 in 38.521-3, 3 each in 38.521-1, 38.521-2, 38.521-4 and 38.533, 2 each in 38.523-1 and 38.523-3, and 1 in 38.521-5. See `_RANGE_HEAD_RE` in `scripts/tsg/RAN/formal/common/ts_section_number.py`.

## Stage 1-7: Extract references

| Pattern | Example | Relationship |
|---------|---------|--------------|
| `clause X.Y.Z` | `see clause 5.3.1` | `referencesSection` within the same specification |
| `Annex X` | `refer to Annex B` | `referencesSection` to a level 1 annex |
| `TS 38.XXX` | `according to TS 38.521-1` | `referencesSpec` |
| `TS 38.XXX, clause X.Y` | `TS 38.508-1, clause 4.5.3` | `referencesSection` across specifications |

- **Cross-references.** All five working groups use `scripts/tsg/RAN/formal/common/ts_citation.py`. Extract citations to other documents first, then use the remaining text to find local references introduced by `clause`, `subclause`, `Section`, plural forms, or `Annex`. A clause in another document yields an edge only if the document is in scope and the target clause exists in the same release. Skip table cells in the change history.
  - A missed cross-document citation can resolve to the same number in the **current document**. A wrong edge may take the place of a missing one without changing the total. After changing the parser, check samples of added and removed edges against the source text.
  - A comma or opening parenthesis can separate the document from the clause label, as in `TS 38.213 [13] (clauses 9 and 10)`. If the parser misses the parenthesis pattern, an IE clause in 38.331 can incorrectly link to local clauses 9 and 10.
  - A bibliography number can immediately follow a clause without `of`, as in `Annex A.3.3 [15]` and `clause 6.2.3G [4]`. Failing to recognize these as cross-document citations could link annex A.3.3 in reference [15] to annex A.3.3 in the current document. Resolve citations that explicitly name their document, such as `TS 38.213 clause 7.7.1 [6]`, before handling bare bibliography numbers.
  - Clause numbers may have a letter suffix (`5.3B.1.2`), a variant suffix (`6.2.2_1.3`), a dash suffix (`4.2-1`), or a final single-letter component (`9.A`). If the parser drops the last component, it can misread a compound citation such as `clause 9.A, clause 9.1.5` and treat the second clause as local. When the number does not identify an existing section, try dropping the dash suffix or final single-letter component. This also covers a table number such as `4.2-1`, a placeholder such as `8.2.X`, or a typo such as `9.2.A`. Create an edge only if the resulting section exists. Do not guess a different number.
  - A list such as `clauses 5, 6 and 7`, `7.5.2/7.6.2`, or `4 through 6` refers to one document. Expand ranges to include the intermediate clauses. Between a number and an `of/in` document reference, skip only parenthesized clause titles and table numbers.
  - Match each separator and run of whitespace at only one position within each regex branch. If the same whitespace can match at two positions, a failed match on a long list can double the possibilities explored at each separator and slow parsing.

Recorded results:

- `referencesSection`: 79,042 (46,869 within a TS and 32,173 across different TS, across all 66 specification–release combinations).
- `referencesSpec`: 22,409.

## Stage 1-8: Write JSON files

Write a separate JSON file for each specification and release, with an aggregate summary in `parse_summary_release.json`.

```
ontology/output/tsg/RAN/formal/parsed_ts/RAN5/
├── ts_38.508-1_Rel-15.json
├── ...
├── ts_38.561_Rel-19.json          # 66 specification–release combinations
└── parse_summary_release.json     # total · excluded_specs · skipped_spec_releases · per_spec_release
```

JSON structure for each specification and release:

```
{
  "spec_number": "38.533", "release": "Rel-19", "specVersion": "...", "parts": [...],
  "parse_date": "...", "stats": {sections, tables, figures, void_sections, total_references, total_references_spec},
  "sections": [ {sectionId, sectionNumber, sectionTitle, level, isVoid, parentSectionId,
                 childSectionIds, references, referencesSpec} ],
  "tables":   [ {tableId, tableNumber, tableCaption, sectionId} ],
  "figures":  [ {figureId, figureNumber, figureCaption, sectionId} ],
  "warnings": [ ... ]
}
```

## Parser statistics (15 TS across 66 specification–release combinations)

Each row sums all releases for that TS. See design specification A.1.3 (b) for the per-release distribution. An earlier overview recorded 24,892 sections for 38.533 and 21,933 for 38.523-1. The detailed table records 25,146 and 22,181 respectively. Both records are preserved pending comparison of the inputs and aggregate counts. Treat them as separate records rather than a single measurement.

| TS | Releases | Sections | Tables | Figures | Void |
|----|-----------|----------|--------|---------|------|
| 38.508-1 | 5 | 2,829 | 5,199 | 246 | 43 |
| 38.508-2 | 5 | 277 | 496 | 0 | 4 |
| 38.509 | 4 | 519 | 3 | 102 | 8 |
| 38.521-1 | 5 | 10,171 | 5,457 | 153 | 187 |
| 38.521-2 | 5 | 4,465 | 2,639 | 136 | 82 |
| 38.521-3 | 5 | 7,703 | 1,246 | 20 | 81 |
| 38.521-4 | 5 | 7,758 | 3,123 | 64 | 50 |
| 38.521-5 | 3 | 1,261 | 624 | 36 | 11 |
| 38.522 | 5 | 54 | 82 | 0 | 6 |
| **38.523-1** | 5 | **22,181** | **22,393** | **805** | **135** |
| 38.523-2 | 5 | 52 | 58 | 0 | 2 |
| 38.523-3 | 4 | 916 | 168 | 114 | 22 |
| **38.533** | 5 | **25,146** | **17,768** | **318** | **116** |
| 38.551 | 2 | 208 | 127 | 74 | 5 |
| 38.561 | 3 | 563 | 105 | 83 | 0 |
| **Total** | **66** | **84,103** | **59,488** | **2,151** | **752** |

The parser skipped 117 specification–release combinations without an extracted DOCX body. See `skipped_spec_releases` in `parse_summary_release.json` for the reasons.

## Warning breakdown (4,866 total)

| Type | Count | Cause and handling |
|------|-------|--------------------|
| `Invalid section number` | 2,766 | The paragraph has a heading style but its first token fails the numbering grammar, as with `Editor's Note` or numbered test procedure steps. Create no section |
| `Duplicate table ID resolved` | 698 | The same table number recurs in a release. Keep both and give the later one a suffix such as `_2` |
| `Duplicate figure ID resolved` | 447 | The same figure number recurs. Handle as for tables |
| `Duplicate section ID` | 228 | The same clause number recurs in a release. Keep the first section and append later body text to it |
| `Promoted non-heading paragraph` | 698 | A section heading uses a body style. Create a section only when nearby section numbers confirm that it is next (`seq.promote`) |
| `Recovered section number` | 27 | The first token of a heading-styled paragraph violates the numbering grammar. Recover it only when exactly one next section is supported by the document sequence, from a typo candidate inferred from the preceding number or a number attached to the end of the previous sentence. Return the sentence before that number to the preceding section's body (`seq.recover`) |
| `Annex title from next paragraph` | 2 | An annex heading such as `Annex G (normative):` ends without a title, which appears in the next paragraph. Take the next paragraph as its title |

The counts group entries in each JSON `warnings` array by the message preceding the first `:`.

## Script

| Script | Purpose |
|--------|---------|
| `scripts/tsg/RAN/formal/RAN5/phase-3/ts-parser/parse_ts_docx.py` | Collect and merge parts, filter TOC styles, build the hierarchy, extract tables, figures, and references, and write JSON |

## Run the parser

```bash
python3 scripts/tsg/RAN/formal/RAN5/phase-3/ts-parser/parse_ts_docx.py
```

The recorded low-priority run with `nice` and `ionice` took about 53 minutes, with 38.533 and 38.523-1 taking most of that time. The output JSON occupied about 48 MB.

## File locations

```
data/corpus/tsg/RAN/formal/TS/RAN5/source/              # Input: DOCX per spec/Rel-NN (source files and derived conversions, ts_release_slots)
ontology/output/tsg/RAN/formal/parsed_ts/RAN5/          # Output: 66 JSON files and parse_summary_release.json
```

## Related documentation

- [Phase 3 overview](README.md)
- [Step 2: Neo4j loading](step2_neo4j_loading.md)
- [Step 3: CQ validation](step3_validation.md)

## Change history

| Date | Change |
|------|--------|
| 2026-04-14 | Parsed 15 TS, with 10,349 sections, 25,911 tables, 924 figures, 223 void sections, and 2,117 warnings |
| 2026-04-27 | Reran the Phase 3 TS parser. Deeper subsection parsing raised the count to 33,948 sections. The data integrity check passed with no duplicates or orphans |
| 2026-05-04 | Updated the documented section count to 33,948 |
| 2026-09-24 | Replaced the recorded statistics, warning counts, output layout, and run time using measurements from 66 release-aware combinations: 83,381 sections, 59,471 tables, 2,151 figures, 740 void sections, and 4,234 warnings. Updated the description of numbering to match the shared grammar |
| 2026-10-17 | Fixed cross-document citation parsing in `ts_citation` for parentheses between the clause label and document, bibliography numbers after clause numbers, final letter components, lists, and ranges. Reparsed and reloaded. `REFERENCES_SECTION` rose from 52,600 to 79,042 by adding 26,634 edges and removing 192 edges that incorrectly linked citations to a different document to the same clause number in the current TS. `REFERENCES_SPEC` rose from 14,679 to 22,409. Sections, tables, figures, and hierarchy were unchanged across 67 structure files. Cross-TS clause edges rose from 20,530 to 32,173. There were no edges across releases. All 49 CQs passed |

## Parser verification after the reference correction

The statistics and change history above preserve earlier runs. After the correction, the parser produced JSON for 15 TS across 66 specification–release combinations and one summary file. An independent input-list comparison confirmed 117 combinations skipped for missing inputs and 0 excluded specifications. The native release validator exited with code 0. The corrected parser output contained 84,103 sections, 752 void sections, 59,488 tables, 2,151 figures, 78,912 section references, 22,409 specification references, and 4,866 warnings. See the locally generated summary at `ontology/output/tsg/RAN/formal/parsed_ts/RAN5/parse_summary_release.json` and the [native release validator](../../../../../../../scripts/tsg/RAN/formal/RAN5/phase-3/ts-parser/validate_release_integrity.py).

The correction covers the reviewed reference extraction paths. A separate comparison checked unchanged fields and the order of specification references. The review covered 201 contexts associated with changed references. It did not cover all unchanged citations or measure overall citation recall. RAN5 Phase 3 loads parser JSON directly without generating separate JSON-LD artifacts on this path. See the [citation extraction code](../../../../../../../scripts/tsg/RAN/formal/common/ts_citation.py) and the locally generated summary, which is excluded from the distribution.

After loading, the parser JSON and database contained the same pairs of section references. An independent generator count agreed on 78,912 section references overall and 20,476 targeting TS 38.533. Parser completion, the database comparison, and CQ results have separate records. All four follow-up native checks exited with code 0. Baseline drift evaluated 85 entries, all in range, with 0 drift and 0 skipped. Tier 1 and Tier 2 generator checks each exited with code 0 in verify-only mode. The common data quality CQs returned 85 PASS, 0 NO_DATA, and 0 FAIL. See the locally generated reports at `logs/common/data-integrity/baseline_drift_report.json` and `logs/common/cq-data-quality/last_run_results.json`, both excluded from the distribution. The full integrity check was not rerun after adopting this correction.
