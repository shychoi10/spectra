# Step-1: Report Parsing & JSON-LD Generation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-2/step1_parsing.md)

## Overview

Parse the 61 RAN4 Final Reports (DOCX) to extract Resolutions and embedded tables, figures, and charts, then convert those records to JSON-LD.

## Stages

| Stage | Task | Status |
|-------|------|------|
| 1-1 | Parse Final Reports. | ✅ Complete |
| 1-2 | Extract Resolutions. | ✅ Complete |
| 1-3 | Extract embedded tables, figures, and charts. | ✅ Complete |
| 1-4 | Generate JSON-LD instances. | ✅ Complete |

## Pipeline

```
Final Reports (61 DOCX files)
RAN4#78 through RAN4#119 (including 19 bis meetings)
        │
        ▼
┌────────────────────────────────────────────┐
│  1. Map table of contents to agenda items   │
│     - toc 1–7 and uppercase TOC 1–3         │
│  2. Build sections                         │
│     - Treat R4_Topic, FP, and TH as body    │
│  3. Extract decisions                      │
│     - Agreement / Conclusion / WA          │
│  4. Extract embedded tables               │
│     - Many RF measurement and EMC tables   │
└────────────────────────────────────────────┘
        │
        ▼
┌────────────────────────────────────────────┐
│  Generate JSON-LD (01_parse_all.py)         │
│  - Resolutions (three types)               │
│  - Tables                                  │
│  No summaries.jsonld (no moderator class)  │
└────────────────────────────────────────────┘
        │
        ▼
JSON-LD instances (6,369 across six files)
```

## RAN4 Parsing Characteristics

| Item | RAN4 | Basis |
|------|------|------|
| Moderator markers beside agenda headings | **0** | Preliminary scan. Phase 1 handles separate Moderator summary TDocs ([README](README.md#ran4-design-choices)). |
| Summary class | **Out of scope** | CQ4 is out of scope. |
| summary_extractor.py | **None** | There is no separate Summary class. |
| TDoc reference pattern | **R4-\d{7}** (seven digits) | RAN4 TDoc format. The parser also recognizes variations as described below. |
| bis forms | **Three variants, normalized to lowercase** | Matches Phase 1. |
| Covers bearing the next meeting number | **RAN4-99-e, 100-e, and 101-e are parsed** | The reports were contributed as TDocs for approval at the next meeting (R4-2111700, R4-2116999, and R4-2200001). The headers identify that next meeting, while the body covers the meeting indicated in the filename. They yielded 46, 168, and 174 decisions respectively. |
| Heading styles | **toc 1–7, uppercase TOC 1–3, R4_Topic, FP, TH** | Scan of all 56 reports in the style-check set. |
| Meeting scope | **RAN4#78 through #119** (Phase 2 parses all 61 Final Report files) | Counted from the Final Reports. The Phase 1 [P1-V04] count of 61 Meeting nodes comes separately from TDoc_List. |

> Note: TDoc numbers in the body use the shared `tdoc_number` rule in `scripts/tsg/RAN/formal/common/decision_marks.py`. The rule accepts a gap after the dash as in `R4- 1902889` (in `AGR-90bis-6.11.3.2.5-001`) and accepts Unicode hyphens. It accepts a missing hyphen only when there is no adjacent letter or digit. It stores the normalized number, such as `R4-1902889`. The historical comparison against strictly formatted numbers found one additional decision reference and no removals.

> Note: A heading beneath a numbered agenda item may have a higher outline level than the agenda heading or contain no text. If it has no parent on the section stack, its section becomes UNKNOWN and decisions beneath it lose their agenda. In `report-parser/agenda_matcher.py`, `inherit_unnumbered` assigns the previous agenda P only when the next agenda N continues forward in the same branch. N must be a descendant of P or the next number with the same parent as P. A backward jump, missing following number (as in a repeated meeting summary or annex), or gap between top-level numbers (such as 11 to 12) can mark a new agenda, so the section stays UNKNOWN. The rule changed no RAN4 sections or decisions, and 119 sections remained UNKNOWN.

## ID Format

### Resolution

```
{TYPE}-{MEETING}-{AGENDA}-{SEQ}
```

| Component | Example |
|------|------|
| `TYPE` | `AGR`, `CON`, `WA` |
| `MEETING` | `98`, `78Bis`, `98bis`, `101-bis` |
| `AGENDA` | `6.6.3`, `7.13` |
| `SEQ` | `001`, `002` (three digits) |

**Example**: `AGR-98-8.1-001` is the first Agreement under agenda item 8.1 at RAN4#98.

### Table

```
TBL-{MEETING}-{SEQ}
```

**Example**: `TBL-98-001` is the first Table at RAN4#98.

## Output Files

| File | Instance count |
|------|-------------|
| `resolutions_agreements.jsonld` | 4,361 |
| `resolutions_conclusions.jsonld` | 98 |
| `resolutions_working_assumptions.jsonld` | 4 |
| `tables.jsonld` | 1,487 |
| `figures.jsonld` | 403 |
| `charts.jsonld` | 16 |
| **Total** | **6,369** |

## Figure Files and Per-Meeting Storage

When multiple DOCX parts belong to the same figure in the caption-based extraction path, keep the existing Figure ID and primary file path and save the other parts as additional files. The parsed JSON `more_file_paths` list maps to JSON-LD `moreFilePaths` and the matching Neo4j Figure property. The primary path still uses `file_path` or `filePath`. A figure without additional parts is readable through the existing fields, and the rules for creating a Figure per part when no caption exists remain the same. This preserves the DOCX media parts and drawing XML. Use a viewer appropriate to the file format to display them.

`01_parse_all.py` prepares the parsed JSON and the table, figure, and chart files for one meeting in a temporary directory, then replaces the existing output for that meeting. A parsing or serialization error leaves the existing files intact. An error during replacement restores the previous files. If recovery itself fails, the temporary directory identified in `GenerationRecoveryError` is retained. Check those files before retrying. The parser also rewrites additional figure paths from the temporary location to their final location.

Files are replaced in sequence, so avoid reading a meeting's output while reparsing that same meeting. After a forced process termination, verify that the JSON and attachments came from the same run. Run JSON-LD generation and loading into Neo4j as separate steps.

## Scripts

| Script | Purpose |
|----------|------|
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/01_parse_all.py` | Orchestrates parsing. |
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/report_parser.py` | Parses the report structure. |
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/toc_parser.py` | Maps the table of contents to agenda items, reading styles directly from XML. |
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/agenda_matcher.py` | Matches agenda items. Prefer the number in a heading and compare to the table of contents only for unnumbered headings. |
| `scripts/tsg/RAN/formal/common/agenda_number.py` | Shared agenda-number grammar for the five WGs. Table of contents lines, headings, and paragraph starts all use it. Accept a period after the number (`2.\tGeneral`) and a lowercase suffix on the last part (`11.4.6a`), but reject ranges (`4-5`) and lists (`8.11, 8.12`). The recorded RAN4 set had zero TOC lines previously dropped because of a trailing period. |
| `scripts/tsg/RAN/formal/common/docx_text.py` | Reads paragraphs and table cells across the five WGs. `body_paragraphs` traverses body order, including paragraphs in block-level `w:sdt`. `final_text` keeps tracked insertions and discards deletions. Table and figure extraction share `iter_blocks`. Text parts use the corrections from `doc_fields`, and `symbol_fonts` maps symbol font characters (`w:sym`, text runs in symbol fonts, and equation text) to their rendered form. `_field_view` skips text, formulas, and figures in field instructions between `begin` and `separate`, which Word does not render. It reads a .doc-compatible `QUOTE` formula only once, at its paired rendered equation. |
| `scripts/tsg/RAN/formal/common/doc_fields.py` | Corrects fields for the five WGs. In body, footnote, and endnote parts, it restores field values that LibreOffice recalculated during .doc conversion from the corresponding original .doc in the same folder. It returns original .doc frames converted into text boxes to body positions. It removes stray field instructions in the result, field errors such as 'Error! Reference source not found.', and text hidden with the vanish property. |
| `scripts/tsg/RAN/formal/common/symbol_fonts.py` | Reads Symbol, Webdings, Wingdings, Wingdings 2, and Wingdings 3 characters as Unicode for the five WGs. It uses a run's `w:rFonts` to find the rendering font and maps glyph positions (`10 ´ P` to `10 × P`). For fonts not in the map, `font_aliases` checks `w:altName` in `word/fontTable.xml` for a supported symbol font. The module header records the sources of the mappings. |
| `scripts/tsg/RAN/formal/common/caption.py` | Parses captions such as `Table 8.1-1: …` for all five WGs. It reads to the end of the caption across `w:br` line breaks and collapses whitespace. It uses the first text-box paragraph only when the paragraph itself has no text. The same numbering grammar as for TDoc captions accepts annex letters, letter suffixes, placeholders, and Roman numerals (see below). |
| `scripts/tsg/RAN/formal/common/meeting_slot.py` | Stages per-meeting JSON, tables, figures, and charts before replacement, and restores existing files on an in-process replacement error. Shared by all five WGs. A successful reparse replaces the whole attachment directory for the meeting, leaving no outdated ordinal filenames. |
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/decision_extractor.py` | Extracts Resolutions, finding styles through `_fast_style_id`. |
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/table_extractor.py` | Extracts tables. |
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/figure_extractor.py` | Extracts captioned figures and uncaptioned figure units, excluding the cover and annex. |
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/chart_extractor.py` | Extracts charts (`c:chart` XML). |
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/equation_converter.py` | Converts OMML to LaTeX with Pandoc. Because Pandoc does not read symbol fonts, pass it a copy with equation text mapped to rendered characters by `docx_text.drawn_math`. |
| `scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/models.py` | Defines data models. |

> The [shared symbol font contract](../../../../build/standards/extraction_policy.md#shared-symbol-fonts) covers symbol font extraction and historical corpus checks. This page records observations about formulas, captions, and document handling for RAN4.

> Note: The Final Report table and figure caption patterns (`caption.TABLE` and `caption.FIGURE`) use the same section-number grammar as TDoc captions. The number can include annex letters, letter suffixes, placeholders, and Roman numerals, as in `Table 6.1.1-x`, `Table A.3-1`, `Table 7.3.1.1.2-5E`, `Table X.12`, and `Figure E-1`. The old digits, periods, and hyphens grammar read the energy-saving table in RAN1#111 as number `6.1.1` and incorrectly prefixed the title with `x:`. Treat a dash surrounded by spaces as a separator, as in the caption for the 256-QAM CQI table in RAN1#91, whose number is `1`. Of 1,846 paragraphs beginning with Table or Figure across 280 Final Reports from five WGs, this grammar changed the number read from 292 paragraphs (RAN1 227, RAN2 4, RAN3 4, RAN4 47, and RAN5 10). The 47 RAN4 cases were all tables, including `Table 8.12.1.1.3-x1`, `Table B.2.2-2`, and `Table 7.3B.2.3.1-2`. A caption within the three paragraphs before a table includes it without heuristics (`table_extractor._detect_caption`). If a newly recognized caption causes a table to be included, each subsequent sequential ID (`TBL-{meeting}-{SEQ}`) increases by one. A change to the table number also changes the filename suffix, which replaces periods in that number with hyphens. Reprocessing a sample of nine meetings preserved the table counts and IDs. Caption text changed on five tables in RAN4#82bis, three in RAN4#80bis, and one in RAN4#90. The grammar still does not accept a suffix after a placeholder. It reads the transmission bandwidth table with `Table x.y-z` in RAN4#82bis as `x.y`. It does not distinguish prose after the number from caption text, so a sentence introducing `Table B.2-1` as the only table in a section in RAN5#100 also receives a number. It does not read figure captions without a separator after the number, as in the CSI compression inference example caption where `Figure X` is followed by no separator in RAN1#114bis.

> Note: A table whose first-column cells are all TDoc header field names (`Agenda Item:`, `Source:`, `Title:`, and `Document for:`) is not a technical table (`table_extractor._is_tdoc_header`, common to all five WGs). The report's own header can satisfy the row, column, and numeric conditions for a table without a caption because it has four rows and two columns and contains numbers such as `2.1` and `RAN5#111`. RAN5#111's first table was previously mistaken for a technical table and assigned `TBL-111-001`. Captioned tables skip this check. The rule removed no tables from the recorded RAN1–4 output (remeasured counts were 1,518, 55, 24, and 1,487 respectively).

## How to Run

```bash
# Parse all 61 meetings.
python3 scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/01_parse_all.py

# Parse only the specified meetings.
python3 scripts/tsg/RAN/formal/RAN4/phase-2/report-parser/01_parse_all.py --meetings RAN4#98 RAN4#98bis
```

> Note: Stored file paths (report `docx_path` and table, figure, and chart `file_path`) are relative to the repository root (`models.repo_relative`). The paths remain valid if you move the repository. Readers open them relative to the root and still support historical absolute paths. Paths outside the repository, such as an external output directory supplied on the command line, have no repository-relative base and stay as provided.

## File Locations

```
ontology/
├── input/tsg/RAN/formal/meetings/RAN4/Final_Report/  # Input: 61 DOCX files (all parsed)
│
└── output/tsg/RAN/formal/
    ├── parsed_reports/RAN4/                          # 61 parsed JSON files plus _summary_report.json
    ├── tables/RAN4/                                  # Extracted HTML tables
    ├── figures/RAN4/                                 # Extracted figures
    ├── charts/RAN4/                                  # Extracted chart XML
    └── instances/phase-2/RAN4/                       # Six JSON-LD instance files
```

> Note: Write tables, figures, and charts separately for each meeting under `tables/RAN4/RAN4_{meeting}/`, `figures/RAN4/RAN4_{meeting}/`, and `charts/RAN4/RAN4_{meeting}/`. Finish extraction in a temporary directory before replacing the directory for that meeting (`meeting_slot.publish_generation`). Extract a figure from the element immediately before its `Figure N:` caption, or from an uncaptioned figure unit (`docx_figures.report_units`). The uncaptioned path includes DrawingML, VML, and non-equation OLE objects, with no minimum size. It excludes blocks before the cover boundary `cover_end` and blocks from the annex start onward, and passes chart units to the chart extractor. The historical build found 403 figures in 35 meetings: six captioned and 397 uncaptioned, with 319 PNGs, 40 EMFs, 30 WMFs, 11 JPEGs, and three XML-only drawings. It found 16 figure units containing `c:chart` across 14 meetings. Of those, 13 were contribution and CR distribution charts labeled `Figure 1` in the range of meetings 108 through 116. The three uncaptioned charts (102-e, 109, and 110) get generated labels of the form `Chart N` from `chart_extractor.py`, so a nonempty caption does not guarantee a caption in the report. Convert OMML in table cells to LaTeX for the table's `equations` field. The recorded run found 60 equations in 15 tables (24 in 88, 19 in 93, nine in 86bis, three in 78, two in 102-e, and one each in 104-e, 105, and 92bis). Decision body formulas have an `[EQUATION]` placeholder in `content` and converted text in `contentWithEquations` (32 Agreements and one Conclusion). Convert OMML to LaTeX. Convert OLE objects from Equation Editor 3.0 or MathType into the linear text provided by `ole_equation`. Leave `[EQUATION]` only for unreadable objects (`equation_converter.py`). The recorded `contentWithEquations` output retained no `[EQUATION]` placeholders. See the next note for linking decisions to tables, figures, and charts. Incremental mode (`--meetings`) uses the same `_meeting_entries` path as full mode. Rerunning five meetings incrementally (78, 89, 93, 104-e, and 110bis) matched the full-run output for all six files.

> Note: Link decisions to tables, figures, and charts by the body blocks occupied by the decision. The parser stores `body_blocks` for each decision, a half-open range starting at the marker block and ending before the end paragraph block. These are `docx_text.iter_blocks` indices, like the object's `paragraph_index`. `01_parse_all._embedded_in_decision` writes `hasTable`, `hasFigure`, or `hasChart` only when `paragraph_index` falls within that range. Both full and incremental mode go through `_meeting_entries`. A table inside that range is the same table `decision_extractor._extract_content` reads as part of the decision. The previous rule matched `Table N`, `Figure N`, or `Chart N` mentions in text against captions in the same meeting. It linked `AGR-110bis-6.20.5-004` to `CHT-110bis-001`, although the decision referred to a test illustration in a contribution and the chart was the contribution distribution `Figure 1` at the start of the meeting report. All 13 such RAN4 distribution charts are outside decision body text. The previous rule also kept only the last table when several tables shared a number. That linked `AGR-110bis-9.9.4-001` to the next decision's `TBL-110bis-004` instead of the `Table 2.1-1` on SL intra-band non-contiguous CA inside its own body (`TBL-110bis-003`). Reprocessing RAN4#110bis with the corrected parser changed three links to four: the chart link disappeared, the table link was corrected, and two unnumbered table links were added. Each table belongs to one decision. JSON-LD generation stops on parsed JSON without a `body_blocks` field. Reparse that meeting first. If the field is null because no body block index could be built, the loader does not link attachments.

> Note: In some reports, decisions occur in a single-row table box with `Agreements:` at the top of a cell followed by the agreements. A body-paragraph-only extraction missed these decisions. For tables outside every decision body, the extractor reads the cell paragraphs separately with the same marker rules (`decision_marks.decision_spans`) through `decision_boxes.box_marks`, shared by all five WGs. It skips rows with a cell devoted entirely to a TDoc or meeting number, such as TDoc or liaison statement lists and meeting schedules. It also skips tables after the annex heading. The last body paragraph before the table supplies the agenda, and `body_blocks` contains just the table block. For example, RAN4#90 `AGR-90-6.11.3-001`, an agreement not to define a gap requirement capability signal, comes from the table at block 11740 (`body_blocks` `[11740, 11741)`). The recorded output found 81 table-box decisions across six reports: 79 Agreements and two Working Assumptions.

> Note: Reports converted from .doc can render an equation as an image while storing an editable copy in a `QUOTE` field instruction. Reading both duplicates the equation. In RAN4#98-e `AGR-98-e-7.7.1-003`, the line after `Option 1A:` had been read as `[FIGURE][FIGURE]`. Ignoring the instruction yielded a single `[FIGURE]`. The editable formula can be stale after an edit if it was not recalculated. Use `EQUATION_TEXT` from the rendered equation object if available. See the `docx_text._field_view` header for the full rule.

> Note: Decision body formulas use the same `contentWithEquations` rules as RAN1 (see the equation processing section in `docs/tsg/RAN/formal/RAN1/phase-2/step1_parsing.md`). The parser rereads the same `content` block range with `build_text_with_latex` and `table_text_with_latex`. If you change the range, update `_extract_content`, `_build_content_with_equations`, and `_box_content_with_equations` together. Text from OLE equation objects and MathType equation images (`w:drawing` or `w:pict`) is attached only when opening via `docx_text.open_document` or reading a part via `docx_text.zip_part`. `zip_part` reads a part with figure units even if it contains no OLE object. Eight RAN4 reports (80Bis, 82, 83, 84, 86, 87, 97-e, and 105) contain equation images but no OLE equation object in the body. A decoder that requires an OLE object would omit their equation text.

> Note: A decision mentioned in a contribution's `Abstract` field is not a decision of the current meeting when it refers to another WG. The RAN4-88bis and RAN4-90 Final Reports begin some abstracts for responses to RAN2 liaison statements by referring to a prior RAN2 agreement. `decision_marks._WG_DECISION` classifies the phrase as another WG's decision only when the WG directly modifies the decision term (such as `RAN2 agreement` or `agreed in RAN2`). If the number differs from the current WG (`own_wg`), `abstract_quote` drops the marker in that cell. A separate WG mention on the same line, such as `RAN4 should inform RAN2`, names a recipient and does not make it another WG's decision.

## RAN4 Exceptions

### Lowercase bis Normalization

Normalize `Bis` to `bis` in line with Phase 1 `canonicalMeetingNumber`.

- `RAN4#78bis` (filename 78Bis becomes lowercase)
- `RAN4#98bis` (already lowercase)
- `RAN4#101-bis` (hyphenated form)

### Parse RAN4-99-e

The parser used to skip this file via `SKIP_FILES = {"Final_Report_RAN4-99-e.docx"}`. It had been populated by an annex from the next meeting (the `Annex A` contribution list) rather than the report. When report selection began excluding annex documents, the file was replaced by the actual report, R4-2111700. The skip entry was no longer needed and was removed (`get_all_reports` in `01_parse_all.py`). The recorded output for this report contains 46 decisions and two tables.

### RF and EMC Tables

RAN4 reports contain many RF performance and EMC test tables. The recorded output contains 1,487 tables.

## Related Documents

- [Phase 2 overview](README.md)
- [Step 2: Neo4j loading](step2_neo4j.md)
- [Step 3: CQ validation](step3_validation.md)
- [Phase 2 Spec](design-spec/tdoc_ontology_specs(Final_report).md)

## Change History

| Date | Change |
|------|----------|
| 2026-04-09 | Completed first parse (1,985 Resolutions, 1,388 Tables). |
| 2026-04-09 | Generated JSON-LD (four files, 3,373 instances). |
| 2026-04-15 | **v2 reimplementation**. Restored Figure (28), Chart (13), and Equation extraction (580 OMML tags: 510 m:oMath and 70 m:oMathPara), correcting the Spec's out-of-scope entry. Direct access to XML styles accelerated the TOC parser by 738× and decision_extractor by 115× in the recorded comparison. Generated six JSON-LD files with 3,414 instances. |
| 2026-04-21 | Applied v13 audit G-V13-02. Aligned the equation count from 22 to 580 with the corrected value in Spec P2-V09 v2. |
