# Step-1: Report Parsing & JSON-LD Generation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-2/step1_parsing.md)

## Overview

Parse 37 RAN5 Final Reports (DOCX) to extract Conclusions, embedded tables and figures, and `discussionText`, then convert those records to JSON-LD.

The completion status and counts on this page refer to the recorded parse of those 37 reports. When you rerun the parser, check your selected inputs against the new summary and JSON-LD files.

## Stages

| Stage | Task | Status |
|-------|------|------|
| 1-1 | Parse Final Reports. | ✅ Complete |
| 1-2 | Extract Conclusions. | ✅ Complete |
| 1-3 | Extract embedded tables. | ✅ Complete |
| 1-3b | Extract embedded figures. | ✅ Complete (zero outputs, see below) |
| 1-4 | Extract `discussionText` (RAN5 only). | ✅ Complete |
| 1-5 | Generate JSON-LD instances. | ✅ Complete |

## Pipeline

```
Final Reports (37 DOCX files)
RAN5#76 through RAN5#112 (no bis meetings)
        │
        ▼
┌─────────────────────────────────────────────┐
│  1. Map table of contents to agenda items    │
│     - Heading 1–8 and TOC1–8 (standard only) │
│  2. Build sections                          │
│  3. Extract decisions                       │
│     - Conclusions only (zero Agreements)    │
│  4. Extract embedded tables and figures     │
│  5. Extract discussionText (RAN5 only)       │
│     - Discussion longer than 50 characters  │
└─────────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────┐
│  Generate JSON-LD (01_parse_all.py)          │
│  - Conclusions                              │
│  - Tables                                   │
│  - Figures                                  │
│  - Discussions (RAN5 only)                   │
└─────────────────────────────────────────────┘
        │
        ▼
JSON-LD instances (11,813 across four files)
```

## RAN5 Final Report Parsing Characteristics

A scan of all 37 Final Reports found these RAN5 characteristics.

| Item | Value | Basis |
|------|----|------|
| Resolution subtypes | Conclusion only (87) | Zero Agreement or WorkingAssumption instances across all 37 reports. |
| Conclusion count | 87 | Measured in the parsed reports. |
| Table count | 0 | There are no captioned or technical tables before the annex. See below. |
| Figure count | 0 | All figure units after the cover are in the annex. See the note below and Spec Appendix A [P2-V07]. |
| discussionText | 11,726 | RAN5 Final Reports record discussion inline for each TDoc. Extract text longer than 50 characters. |
| TDoc reference pattern | `R5-\d{6}` (six digits) | Recognizes TDoc numbers in the text, including variations described below. |
| Meeting scope | RAN5#76 through RAN5#112 (37 meetings) | No bis meetings. |
| Heading styles | Heading 1–8, TOC1–8 | No custom styles in a separate check of 35 reports. See “Standard Heading Styles” below. |

> Note: TDoc numbers in report text and TDoc headers use the shared `tdoc_number` rule in `scripts/tsg/RAN/formal/common/decision_marks.py`. The rule accepts a space after the hyphen or a Unicode hyphen. It accepts missing hyphens, such as `R5252827` in RAN5#107, only when there is no adjacent letter or digit. It stores a normalized number such as `R5-252827`. The rule changed no Conclusions in the recorded 37 RAN5 Final Reports.

> Note: A heading beneath a numbered agenda item may have a higher outline level than the agenda heading or contain no text. If it has no parent on the section stack, its section becomes UNKNOWN and decisions beneath it lose their agenda. In `report-parser/agenda_matcher.py`, `inherit_unnumbered` assigns the previous agenda P only when the next agenda N continues forward in the same branch. N must be a descendant of P or the next number with the same parent as P. A backward jump, missing following number (as in a repeated meeting summary or annex), or gap between top-level headings (such as 11 to 12) can mark a new agenda, so the section stays UNKNOWN. In RAN5, 1,600 sections with empty heading paragraphs gained an agenda, reducing the UNKNOWN count from 2,605 to 1,005. Decision and discussion agenda assignments stayed the same.

## ID Format

### Conclusion

```
CON-{MEETING}-{AGENDA}-{SEQ}
```

| Component | Example |
|------|------|
| `MEETING` | `81`, `99`, `110` |
| `AGENDA` | `6.5.9.14`, `7.2.3` |
| `SEQ` | `001`, `002` (three digits) |

**Example**: `CON-81-7.2.3-001` is the first Conclusion for agenda item 7.2.3 at RAN5#81.

### Table

```
TBL-{MEETING}-{SEQ}
```

**Example**: `TBL-81-001` represents the first Table at RAN5#81.

## Output Files

| File | Instance count |
|------|-------------|
| `resolutions_conclusions.jsonld` | 87 |
| `tables.jsonld` | 0 |
| `figures.jsonld` | 0 |
| `discussions.jsonld` | 11,726 |
| **Total** | **11,813** |

## Figure Files and Per-Meeting Storage

When multiple DOCX parts belong to the same figure in the caption-based extraction path, keep the existing Figure ID and primary file path and save the other parts as additional files. The parsed JSON `more_file_paths` list maps to JSON-LD `moreFilePaths` and the matching Neo4j Figure property. The primary path still uses `file_path` or `filePath`. A figure without additional parts is readable through the existing fields, and the rules for creating a Figure per part when no caption exists remain the same. This preserves the DOCX media parts and drawing XML. Use a viewer appropriate to the file format to display them.

`01_parse_all.py` prepares the parsed JSON and the table and figure files for one meeting in a temporary directory, then replaces the existing output for that meeting. A parsing or serialization error leaves the existing files intact. An error during replacement restores the previous files. If recovery itself fails, the temporary directory identified in `GenerationRecoveryError` is retained. Check those files before retrying. The parser also rewrites additional figure paths from the temporary location to their final location.

Files are replaced in sequence, so avoid reading a meeting's output while reparsing that same meeting. After a forced process termination, verify that the JSON and attachments came from the same run. Run JSON-LD generation and loading into Neo4j as separate steps.

## Scripts

| Script | Purpose |
|----------|------|
| `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/01_parse_all.py` | Orchestrates parsing. |
| `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/report_parser.py` | Parses the report structure. |
| `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/toc_parser.py` | Maps the table of contents to agenda items. |
| `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/agenda_matcher.py` | Matches agenda items. Prefer the number in a heading and compare to the table of contents only for unnumbered headings. |
| `scripts/tsg/RAN/formal/common/agenda_number.py` | Shared agenda-number grammar for the five WGs. Table of contents lines, headings, and paragraph starts all use it. Accept a period after the number (`2.\tGeneral`) and a lowercase suffix on the last part (`11.4.6a`), but reject ranges (`4-5`) and lists (`8.11, 8.12`). The recorded RAN5 set had 16 TOC lines previously dropped because of a trailing period. |
| `scripts/tsg/RAN/formal/common/docx_text.py` | Reads paragraphs and table cells across the five WGs. `body_paragraphs` traverses body order, including paragraphs in block-level `w:sdt`. `final_text` keeps tracked insertions and discards deletions. Table extraction uses the same `iter_blocks` traversal. Text parts use the corrections from `doc_fields`, and `symbol_fonts` maps symbol font characters (`w:sym`, text runs in symbol fonts, and equation text) to their rendered form. `_field_view` skips text, formulas, and figures in field instructions between `begin` and `separate`, which Word does not render. It reads a .doc-compatible `QUOTE` formula only once, at its paired rendered equation. |
| `scripts/tsg/RAN/formal/common/doc_fields.py` | Corrects fields for the five WGs. In body, footnote, and endnote parts, it restores field values that LibreOffice recalculated during .doc conversion from the corresponding original .doc in the same folder. It returns original .doc frames converted into text boxes to body positions. It removes stray field instructions in the result, field errors such as 'Error! Reference source not found.', and text hidden with the vanish property. |
| `scripts/tsg/RAN/formal/common/symbol_fonts.py` | Reads Symbol, Webdings, Wingdings, Wingdings 2, and Wingdings 3 characters as Unicode for the five WGs. It uses a run's `w:rFonts` to find the rendering font and maps glyph positions (`10 ´ P` to `10 × P`). For fonts not in the map, `font_aliases` checks `w:altName` in `word/fontTable.xml` for a supported symbol font. The module header records the sources of the mappings. |
| `scripts/tsg/RAN/formal/common/caption.py` | Parses captions such as `Table 8.1-1: …` for all five WGs. It reads to the end of the caption across `w:br` line breaks and collapses whitespace. It uses the first text-box paragraph only when the paragraph itself has no text. The same numbering grammar as for TDoc captions accepts annex letters, letter suffixes, placeholders, and Roman numerals (see below). |
| `scripts/tsg/RAN/formal/common/meeting_slot.py` | Stages per-meeting JSON, tables, and figures before replacement and restores existing files on an in-process replacement error. Shared by all five WGs. A successful reparse replaces the whole attachment directory for the meeting, leaving no outdated ordinal filenames. |
| `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/decision_extractor.py` | Extracts Conclusions. |
| `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/table_extractor.py` | Extracts tables. |
| `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/figure_extractor.py` | Extracts figures using both the caption and the uncaptioned figure-unit paths. |
| `scripts/tsg/RAN/formal/common/docx_figures.py` | Defines the figure-unit rules for all five WGs and provides the figure-unit list (`report_units`) and cover boundary (`cover_end`). |
| `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/models.py` | Defines data models. |

> The [shared symbol font contract](../../../../build/standards/extraction_policy.md#shared-symbol-fonts) covers symbol font extraction and historical corpus checks. This page records observations about formulas, captions, and document handling for RAN5.

> Note: The Final Report table and figure caption patterns (`caption.TABLE` and `caption.FIGURE`) use the same section-number grammar as TDoc captions. The number can include annex letters, letter suffixes, placeholders, and Roman numerals, as in `Table 6.1.1-x`, `Table A.3-1`, `Table 7.3.1.1.2-5E`, `Table X.12`, and `Figure E-1`. The old digits, periods, and hyphens grammar read the energy-saving table in RAN1#111 as number `6.1.1` and incorrectly prefixed the title with `x:`. Treat a dash surrounded by spaces as a separator, as in the caption for the 256-QAM CQI table in RAN1#91, whose number is `1`. Of 1,846 paragraphs beginning with Table or Figure across 280 Final Reports from five WGs, this grammar changed the number read from 292 paragraphs (RAN1 227, RAN2 4, RAN3 4, RAN4 47, and RAN5 10). The ten RAN5 cases were all tables, including `Table 7.3A.0.4-1` and `Table 5.5F-1`. An underscore in an identifier like `Table 7.3A.1_1.5-1` is preserved in the filename suffix. A caption within the three paragraphs before a table includes it without heuristics (`table_extractor._detect_caption`). If a newly recognized caption causes a table to be included, each subsequent sequential ID (`TBL-{meeting}-{SEQ}`) increases by one. A change to the table number also changes the filename suffix, which replaces periods in that number with hyphens. Reprocessing a sample of RAN5#76, #78, #82, and #96 still yielded zero tables. The grammar still does not accept a suffix after a placeholder. It reads the transmission bandwidth table with `Table x.y-z` in RAN4#82bis as `x.y`. It does not distinguish prose after the number from caption text, so a sentence introducing `Table B.2-1` as the only table in a section in RAN5#100 also receives a number. It does not read figure captions without a separator after the number, as in the CSI compression inference example caption where `Figure X` is followed by no separator in RAN1#114bis.

> Note: A table whose first-column cells are all TDoc header field names (`Agenda Item:`, `Source:`, `Title:`, and `Document for:`) is not a technical table (`table_extractor._is_tdoc_header`). The report's own header can satisfy the row, column, and numeric conditions for a table without a caption because it has four rows and two columns and contains numbers such as `2.1` and `RAN5#111`. RAN5#111's first table was previously mistaken for a technical table and assigned `TBL-111-001`. Captioned tables skip this check. The 52 tables in an earlier RAN5 output were annex attendee lists, work item lists, and schedules. The current parser does not look at tables beyond the annex boundary (`annex.block_annex_start`). That rule and the header check yield zero accepted tables in the recorded RAN5 run.

## How to Run

```bash
# Parse all 37 meetings.
python3 scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/01_parse_all.py

# Parse only the specified meetings.
python3 scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/01_parse_all.py --meetings RAN5#81 RAN5#99
```

## File Locations

```
ontology/
├── input/tsg/RAN/formal/meetings/RAN5/Final_Report/  # Input: 37 DOCX files
│
└── output/tsg/RAN/formal/
    ├── parsed_reports/RAN5/                          # 37 parsed JSON files
    ├── tables/RAN5/                                  # Extracted HTML tables
    ├── figures/RAN5/                                 # Extracted figures (RAN5_{meeting}/FIG-{meeting}-{SEQ}.*)
    └── instances/phase-2/RAN5/                       # Four JSON-LD instance files
```

> Note: The figure extractor shares the rules used by RAN1, RAN2, and RAN4. For every RAN WG, the baseline from RAN1 calls for preserving figures, tables, and equations with a path back to the source. The old rule counted only body `w:drawing` before the annex with a `Figure N` caption or a minimum size of 50 KB. It considered only top-level `w:drawing` and missed figures encoded as OLE or VML, such as the Visio OLE figure in the RAN3#126 report body. The old RAN5 count was also zero. All references to images at least 50 KB pointed to one identical image (one hash) in `w:object` (OLE), and all pre-annex `w:drawing` figures were smaller than 50 KB and lacked a `Figure N` caption. The current parser combines the caption path (a figure immediately before a `caption.FIGURE` paragraph) with the shared `docx_figures.report_units` path for uncaptioned figure units, without a minimum size. It accepts DrawingML, VML, non-equation OLE objects such as Word.Picture or Visio, shape groups, canvases, SmartArt, and charts, including those inside table cells and text boxes. The cover region ahead of `docx_figures.cover_end`, including the 3GPP logo, and all blocks from `annex.block_annex_start` onward are excluded. Identifying the logo by the cover boundary instead of its hash preserves any body image that repeats it. Because there is no separate chart extractor, chart units remain Figures. For an uncaptioned unit, create one Figure per part. A unit made entirely of shapes with no media part is saved as an `.xml` file. Files go to `ontology/output/tsg/RAN/formal/figures/RAN5/RAN5_{meeting}/FIG-{meeting}-{SEQ}.*`. A figure within a Conclusion's `body_blocks` receives a `hasFigure` relationship by the same rule as tables. RAN5 figures after the cover are all in blocks at or after the annex boundary, leaving no in-scope figures in the recorded reports (see the note in `figure_extractor.py`). If you extend to the annex, define the scope of tables and decisions as well. There is no equation class because the scan found no OMML tags or OLE equation objects. See Spec Appendix A [P2-V07] for figure counts and a breakdown by unit.

> Note: Link decisions to tables by the body blocks occupied by the decision. The parser stores `body_blocks` for each decision, a half-open range starting at the marker block and ending before the end paragraph block. These are `docx_text.iter_blocks` indices, like the table's `paragraph_index`. `01_parse_all._embedded_in_decision` writes `hasTable` only when `paragraph_index` falls within that range. A table inside that range is the same table `decision_extractor._extract_content` reads as part of the decision. The previous rule matched `Table N` references in decision text to caption numbers in the same meeting. Those references usually identify tables in TSs or other TDocs. That rule kept only the last table when caption numbers were repeated and produced zero `hasTable` relationships. JSON-LD generation stops on parsed JSON without a `body_blocks` field. Reparse that meeting first. If the field is null because no body block index could be built, the loader does not link attachments.

> Note: In some reports, decisions occur in a single-row table box with `Agreements:` at the top of a cell followed by the agreements. A body-paragraph-only extraction missed these decisions. For tables outside every decision body, the extractor reads the cell paragraphs separately with the same marker rules (`decision_marks.decision_spans`) through `decision_boxes.box_marks`, shared by all five WGs. It skips rows with a cell devoted entirely to a TDoc or meeting number, such as TDoc or liaison statement lists and meeting schedules. It also skips tables after the annex heading. The last body paragraph before the table supplies the agenda, and `body_blocks` contains just the table block. RAN5 accepts only `Conclusion` markers in these boxes because it reads only Conclusions. The recorded RAN5 output has no table-box decisions.

> Note: Stored file paths (report `docx_path` and table `file_path`) are relative to the repository root (`models.repo_relative`). The paths remain valid if you move the repository. Readers open them relative to the root and still support historical absolute paths. Paths outside the repository, such as an external output directory supplied on the command line, have no repository-relative base and stay as provided.

## RAN5 Exceptions

### Conclusion Only

The RAN5 extractor saves a `Conclusion` marker recognized by the shared `decision_marks` rules as a Resolution. Agreement and Working Assumption markers end the previous Conclusion's body rather than being treated as `Decision:` disposition fields. The recorded output contains 87 Conclusions and no Agreements or Working Assumptions.

### discussionText (RAN5 Only)

Extract discussion associated with each TDoc. The recorded JSON-LD contains 11,726 discussion texts longer than 50 characters. There were 11,729 meeting-level results before deduplication. For the same TDoc discussed at multiple meetings, keep the longest text. Store it as a property of the TDoc node rather than creating a separate node.

### Standard Heading Styles

A separate style check of 35 reports found standard Word Heading 1–8 and TOC1–8 styles and no custom styles. This is not the same input scope as the 37-report parser count above. Check the original inputs for each run before comparing those records.

## Related Documents

- [Phase 2 overview](README.md)
- [Step 2: Neo4j loading](step2_neo4j.md)
- [Step 3: CQ validation](step3_validation.md)
- [Phase 2 Spec](design-spec/tdoc_ontology_specs(Final_report).md)

## Change History

| Date | Change |
|------|----------|
| 2026-04-13 | Completed the first parse (83 Conclusions, 49 Tables, 43,677 Discussions). |
| 2026-04-13 | Generated JSON-LD (three files, 43,809 instances). |
