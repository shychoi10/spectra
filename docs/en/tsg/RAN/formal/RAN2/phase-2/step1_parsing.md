# Step 1 — Report parsing and JSON-LD generation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-2/step1_parsing.md)

## Overview

Parse the RAN2 final reports (61 DOCX files), extract resolutions and embedded tables and figures, and generate JSON-LD.

## Stage

| Stage | Work | Recorded status |
|-------|------|-----------------|
| 1-1 | Parse final reports | Complete |
| 1-2 | Extract resolutions | Complete |
| 1-3 | Extract embedded tables and figures | Complete |
| 1-4 | Generate JSON-LD instances | Complete |

## Pipeline

```text
61 final reports (DOCX), RAN2 #93–#134, including bis meetings
  1. Match the table of contents to agenda items
  2. Build sections
  3. Extract decisions: Agreement, Conclusion, Working Assumption
  4. Extract embedded tables as HTML
  5. Extract embedded figures
    ↓
Generate JSON-LD with 01_parse_all.py
  - Three resolution types
  - Tables and figures
    ↓
5,499 JSON-LD instances in five files in the recorded build
```

## RAN2 input characteristics

| Item | RAN2 | Evidence |
|------|------|----------|
| Moderator or chair | **No structured records** | A scan of 58 reports found one mention. |
| Figure | **71 in 19 reports** | Using the same rules as RAN1 yielded six caption-based and 65 structure-based figures after the cover boundary, outside excluded annexes. |
| Chart | **0** | Full document scan. |
| Equation (OMML or OLE) | **In table cells (18 equations in two tables) and decision text** | The 61 reports contain 28 `m:oMath` and seven `m:oMathPara` elements in six reports. Twenty OLE objects occur in five reports: 16 Visio objects and four equations with an empty ProgID at RAN2 #95. Decision text contains two OMML equations in AGR-109bis-e-6.2.3-003 and two OLE equations each in WA-95-UNKNOWN-001 and its repeat WA-95bis-UNKNOWN-002. |
| `contentWithEquations` | **Only for decisions containing equations** | See the note below for the three decision IDs and equation types. |
| TDoc reference pattern | **R2-NNNNNNN** | The parser also normalizes variants described below. |
| Heading styles | Heading 1–6, MiniHeading, SubHeading, Heading 9 | Three additional styles. |
| Meeting scope | **RAN2 #93–#134** (61, including 19 bis meetings) | |

> `content` contains the `[EQUATION]` marker for search. `contentWithEquations` supports answering and displays LaTeX converted from OMML (or the OMML text if conversion fails) and readable text extracted from equation OLE objects. See `equation_converter.build_text_with_latex`, `decision_extractor._build_content_with_equations`, and `_box_content_with_equations`. The parser sets the field only when `docx_text.has_math` detects an equation in the body blocks. In AGR-109bis-e-6.2.3-003, the parser replaces a marker in an inequality with the LaTeX expression for the QCL SSB parameter. In WA-95-UNKNOWN-001 and its repeat in WA-95bis-UNKNOWN-002, it extracts the DFN and subframe-number expressions from two OLE objects with empty ProgIDs. Retain this field so all three decisions carry more than placeholders.

> The shared `tdoc_number` rule in `scripts/tsg/RAN/formal/common/decision_marks.py` reads TDoc IDs in the body. It accepts whitespace after the hyphen, as in `R2- 2313021` in `AGR-124-7.3.1-003`, and Unicode hyphens. It accepts a missing hyphen only with non-alphanumeric boundaries. Stored IDs use the normalized form `R2-2313021`. The recorded comparison with the stricter pattern yielded one additional decision reference and no lost references.

> A subheading with a higher outline level than the numbered agenda heading, or an empty heading, can leave a section without a parent in the heading stack. The section is then UNKNOWN and its decisions have no agenda assignment. `inherit_unnumbered` in `report-parser/agenda_matcher.py` may assign the preceding agenda P when the following numbered agenda N is a child of P or the next sibling. It leaves the section UNKNOWN when numbers go backward, when the next numbered item is absent (such as in recaps and annexes), or when the heading is between top-level items such as 11 and 12. This rule changed no sections or decisions in the RAN2 comparison before annex handling. The 41 decisions with UNKNOWN agendas at that time were all in recaps: 20 in the LTE breakout recap, 14 in the recap of RAN2 #95bis agreements, four in the Rel-13 agreements recap, two in the recap of RAN2 #95 agreements, and one in a generic summary. For the counts and reasons after applying the annex rules, see the [overview](README.md#recorded-counts).

## Resolution ID format

```
{TYPE}-{MEETING}-{AGENDA}-{SEQ}
```

| Field | Meaning | Example |
|-------|---------|---------|
| `TYPE` | Resolution type | `AGR`, `CON`, `WA` |
| `MEETING` | Meeting number | `93`, `117`, `101bis` |
| `AGENDA` | Agenda item number | `5.1`, `8.11` |
| `SEQ` | Three-digit sequence number | `001`, `002` |

`AGR-117-8.11-001` is the first Agreement under agenda item 8.11 at RAN2 #117.

## Output files

| File | Instances | Size |
|------|-----------|------|
| `resolutions_agreements.jsonld` | 5,026 | 4,798.5 KB |
| `resolutions_conclusions.jsonld` | 23 | 16.6 KB |
| `resolutions_working_assumptions.jsonld` | 322 | 198.8 KB |
| `tables.jsonld` | 57 | 17.6 KB |
| `figures.jsonld` | 71 | 19.2 KB |
| **Total** | **5,499** | **About 4.9 MB** |

## Figure files and per-meeting output

When the caption-based extractor finds several DOCX parts belonging to one figure, it retains the existing Figure ID and primary file path and saves the other parts separately. The parsed JSON stores the extra paths in `more_file_paths`. JSON-LD and the Neo4j Figure use `moreFilePaths`. The main path remains `file_path` or `filePath`, respectively. Figures without additional parts still use those original fields, and the parser continues to create one Figure per part for uncaptained figures. This preserves DOCX media parts and figure XML. Use a viewer that understands the file format.

`01_parse_all.py` prepares one meeting's JSON, tables, and figures in a temporary directory and then replaces the existing outputs for that meeting. It preserves the old files if parsing or serialization fails and restores them if replacement fails. If recovery also fails, `GenerationRecoveryError` records the temporary directory. Inspect it before retrying. The parser rewrites additional figure paths from the temporary location to the final one.

Replacement happens one file at a time. Keep readers of a meeting's output paused while reparsing that meeting. After a forced stop, check that the JSON and its attachments came from the same run. Generate JSON-LD and load Neo4j as separate steps afterward.

## Scripts

| Script | Purpose |
|--------|---------|
| `scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/01_parse_all.py` | Run the parser pipeline. |
| `scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/report_parser.py` | Read the structure of the report. |
| `scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/toc_parser.py` | Map table-of-contents entries to agenda items. |
| `scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/agenda_matcher.py` | Prefer the explicit number in the heading. Match against the text of table-of-contents entries only if the heading has no number. |
| `scripts/tsg/RAN/formal/common/agenda_number.py` | Read agenda numbers in the table of contents, headings, and paragraph starts across all five WGs. Accept a trailing dot (`2.\tGeneral`) and a lowercase suffix (`11.4.6a`). Ranges (`4-5`) and lists (`8.11, 8.12`) are outside the grammar. The previous trailing-dot behavior missed 13 RAN2 table-of-contents entries. |
| `scripts/tsg/RAN/formal/common/docx_text.py` | Read paragraphs and table cells across all five WGs. `body_paragraphs` follows document order, including paragraphs in block-level `w:sdt` elements. `final_text` includes tracked insertions and omits tracked deletions. Table and figure extraction share `iter_blocks`. Text parts first go through `doc_fields`. `symbol_fonts` resolves the visible glyphs for `w:sym`, symbol-font runs, and equations. `_field_view` skips text, equations, and images in the field instruction range from `begin` to `separate`, since Word does not display them. It reads a .doc-compatible `QUOTE` equation once, at the associated equation picture. |
| `scripts/tsg/RAN/formal/common/doc_fields.py` | Repair fields across all five WGs. For the body, footnotes, and endnotes, restore the original .doc values of fields recalculated by LibreOffice and move converted text boxes from .doc frames back into the body. Remove field instructions misplaced in result ranges, unresolved-reference error text, and characters marked `vanish`. |
| `scripts/tsg/RAN/formal/common/symbol_fonts.py` | Normalize Symbol, Webdings, Wingdings, Wingdings 2, and Wingdings 3 to Unicode across all five WGs. Find the display font in a run's `w:rFonts` and map its character slot (for example, make sure the multiplication glyph becomes ×). `font_aliases` reads a font's `w:altName` from `word/fontTable.xml` when that alternate name identifies a supported symbol font. See the module header for the mapping sources. |
| `scripts/tsg/RAN/formal/common/caption.py` | Detect table and figure captions across all five WGs. Continue through `w:br` breaks to the end of the caption paragraph and collapse whitespace. Check the first text-box paragraph only if the outer paragraph has no text of its own. The ID grammar is shared with TDoc caption extraction and supports appendix letters, letter suffixes, placeholders, and Roman numerals (see below). |
| `scripts/tsg/RAN/formal/common/meeting_slot.py` | Stage each meeting's JSON, tables, and figures in a temporary directory across all five WGs and restore the previous output if replacement fails. Successful reparsing replaces the entire attachment directory so older sequence-numbered files do not remain. |
| `scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/decision_extractor.py` | Extract resolutions. |
| `scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/table_extractor.py` | Extract tables and store cell-level OMML converted to LaTeX in `equations`. |
| `scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/figure_extractor.py` | Extract captioned figures and eligible figure units in the body. |
| `scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/annex.py` | Find excluded annex blocks with `annex_blocks`. Exclude their tables and figures and treat breakout annexes as part of the body. |
| `scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/models.py` | Define parser data models. |

> See the [shared symbol-font contract](../../../../build/standards/extraction_policy.md#shared-symbol-fonts) for the glyph-reading rules and previous corpus checks. Equation, caption, and source-document observations for this WG are recorded here.

> Caption IDs (`caption.TABLE` and `caption.FIGURE`) follow the same single-clause numbering grammar as TDoc captions. Examples include `Table 6.1.1-x`, `Table A.3-1`, `Table 7.3.1.1.2-5E`, `Table X.12`, and `Figure E-1`. The older numbers-and-punctuation grammar truncated the RAN1 #111 ID `6.1.1-x` at `6.1.1` and assigned the suffix to the caption text. A dash surrounded by spaces separates the identifier and text, as with Table 1 at RAN1 #91. Of 1,846 paragraphs starting with `Table` or `Figure` in 280 final reports across five WGs, this rule changed the recognized ID in 292 (RAN1: 227, RAN2: 4, RAN3: 4, RAN4: 47, RAN5: 10). The four RAN2 cases are Figure E-1 at meetings #93 through #96. `table_extractor._detect_caption` accepts a table when its caption is within the preceding three paragraphs, without applying uncaptained-table heuristics. Recognizing an additional table in this way shifts the sequential IDs `TBL-{meeting}-{SEQ}` for subsequent tables by one. A changed caption number also changes the filename suffix, which uses hyphens in place of dots. Table and figure outputs were unchanged when the team reparsed the RAN2 #93 sample. The grammar stops before a suffix after a placeholder, so `x.y-z` at RAN4 #82bis yields `x.y`. It can also read an ID at the start of a prose sentence, as with Table B.2-1 at RAN5 #100. The RAN1 #114bis Figure X line does not count as a caption because it has no delimiter after the number.

> `table_extractor._is_tdoc_header` excludes tables with only TDoc header labels in the first column (`Agenda Item:`, `Source:`, `Title:`, and `Document for:`). This is shared across all five WGs. Uncaptioned header tables can meet the size and number-content heuristics: the first table in the RAN5 #111 final report has four rows, two columns, and values such as `2.1` and `RAN5#111` and was once assigned `TBL-111-001`. Captioned tables bypass this check. A recount found no such tables excluded from the current RAN1–4 outputs (1,518 tables for RAN1, 55 for RAN2, 24 for RAN3, and 1,487 for RAN4).

## File locations

```text
ontology/
├── input/tsg/RAN/formal/meetings/RAN2/Final_Report/  # Input: 61 DOCX files
│
└── output/tsg/RAN/formal/
    ├── parsed_reports/RAN2/                         # 61 report JSON files and _summary_report.json
    ├── tables/RAN2/                                 # Extracted HTML tables
    ├── figures/RAN2/                                # Extracted figure files
    └── instances/phase-2/RAN2/                      # JSON-LD instances (five files)
```

> Table and figure extraction use the same rules as RAN1. `annex.annex_blocks` filters excluded annexes and keeps breakout annexes in scope. For a caption of the form `Figure N:`, look for a figure in the immediately preceding body or table-cell element. The fallback path uses all eligible figure units in `docx_figures.report_units`, including DrawingML, VML, non-equation OLE such as Visio, shape groups, drawing canvases, SmartArt, chartex, and units in table cells or text boxes not already captured by the caption path. No minimum file size applies. A 50 KB minimum would exclude small uncaptained figures as well as VML, OLE, shape groups, and figures inside cells. The parser filters the logo with `docx_figures.cover_end` and excludes equation images, equation OLE objects, and units that render only a DrawingML chart. It emits a Figure per part for uncaptained figures. The recorded output includes 71 figures, six caption-based and 65 structure-based, from 19 reports (109-e: 3, 112-e: 12, 113bis-e: 1, 117-e: 1, 119bis-e: 1, 120: 2, 121bis-e: 7, 122: 2, 123: 3, 123bis: 2, 124: 2, 127: 1, 128: 5, 129: 1, 129bis: 8, 130: 3, 131bis: 6, 132: 8, 133bis: 3). Six caption-based figures came from 123 and 133bis, three each. The files were 34 PNG and 37 EMF under `figures/RAN2/RAN2_{meeting}/FIG-{meeting}-{SEQ}.{extension}`. Fifteen figures linked to seven decisions (109-e: 3, 128: 1, 129bis: 7, 131bis: 2, 132: 2). It also extracted 57 tables from 32 meetings. In meeting 117-e it converted 10 and eight cell equations from OMML to LaTeX in the `equations` field of two tables. Decision-body equations are in the three decisions listed above. See the next note for decision links. `models.repo_relative` sets `filePath` relative to the repository root.

> The parser links tables and figures by their position within decision body blocks. `body_blocks` is the half-open range from the marker block to the end of the decision body. Objects use the same `docx_text.iter_blocks` sequence for `paragraph_index`. `01_parse_all._embedded_in_decision` sets `hasTable` and `hasFigure` only for objects within the range. A table in the range is the same table extracted as body text by `decision_extractor._extract_content`. The retired number-matching method compared `Table N` and `Figure N` mentions to captions within the same report. Such mentions often refer to another TDoc or TS (for example Figure 2 in R2-2109483), and duplicate caption numbers were skipped. It yielded zero links of both kinds. Reparse before generating JSON-LD from an older JSON file missing `body_blocks`. A null value means no block map was available and the generator does not link these objects.

> Some decisions appear in single-row boxed tables whose first cell line is `Agreements:`. Body paragraphs alone missed these. `decision_boxes.box_marks`, shared by all five WGs, applies `decision_marks.decision_spans` to the cells of tables outside decision bodies. It skips rows with a cell consisting of a TDoc number or meeting name (for example TDoc or LS lists and work plans), and skips excluded annexes. The preceding main-body paragraph supplies the agenda, and the table itself supplies the one-block `body_blocks` range. At RAN2 #100, `AGR-100-10.3.1.3-001` came from block 4906 and uses range `[4906, 4907)`. The recorded output contains 539 boxed decisions from 56 reports (498 Agreements, 37 Working Assumptions, four Conclusions).

> Decisions come only from in-scope blocks. At each annex heading (`annex.is_annex_heading`), `decision_extractor.py` sets `in_annex = not annex_is_body(text)`. Breakout session annexes at RAN2 #93 through #96 contain minutes from parallel sessions of the same meeting and remain in scope. For other annexes, the extractor skips paragraphs and boxed tables until the next annex heading, using `self._annex_paras`. Source comparison of 253 removed decisions (193 Conclusions, 47 Agreements, 13 Working Assumptions) found that 192 Conclusions came from out-of-scope post-meeting email discussions at #93 (45), #93bis (30), #94 (40), #95 (44), and #95bis (33). The other Conclusion, 40 Agreements, and 13 Working Assumptions remain verbatim elsewhere in the current output, sometimes with another ID. The remaining seven Agreements (`AGR-94-UNKNOWN-003` and `AGR-96-UNKNOWN-001`, `002`, `003`, `004`, `006`, `007`) had been repeated in summaries and item lines still appear in other decisions. Only two #96 V2X and V2V recap entries came from source body lines marked `=>` rather than as an Agreement and so were not read as decisions (see known limits in `README.md`). Match on decision text as well as ID when comparing parses. A changed ID looks like one removal plus one addition in an ID-only diff. The current 15 decisions with UNKNOWN agendas are all in unnumbered recaps in breakout annexes. See the overview's key counts.

## Run

```bash
# Parse all selected reports.
python scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/01_parse_all.py

# Parse only the named meetings.
python scripts/tsg/RAN/formal/RAN2/phase-2/report-parser/01_parse_all.py --meetings RAN2#132 RAN2#101bis
```

## RAN2-specific behavior

### Early Conclusion counts

The initial parse of 58 reports found **171** Conclusions (Spec P2-V02): eight with the formal `[Conclusion]` marker and 163 inline from early meetings (#93 through #95bis). The formal marker was also concentrated in the early meetings. For the distribution after applying the current annex scope, see the [overview](README.md#recorded-counts).

### bis meetings

Nineteen of the 61 meetings are bis meetings. The parser normalizes the `bis` suffix when reading the meeting number from each filename, for example `RAN2#101bis`.

## Related documentation

- [Phase 2 overview](README.md)
- [Step 2 — Neo4j loading](step2_neo4j.md)
- [Step 3 — CQ validation](step3_validation.md)
- [Phase 2 specification](design-spec/tdoc_ontology_specs(Final_report).md)

## Change log

| Date | Change |
|------|--------|
| 2026-03-31 | Completed the initial parse (3,773 resolutions, 138 tables). |
| 2026-03-31 | Generated JSON-LD (four files, 3,728 instances). |
