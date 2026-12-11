# Step-1: Report Parsing and JSON-LD Generation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-2/step1_parsing.md)

## Overview

Parse 60 RAN3 DOCX final reports. Extract resolutions, **moderator summaries**, embedded tables, and embedded figures, then convert them into JSON-LD.

## Stages

| Stage | Task | Status |
|-------|------|--------|
| 1-1 | Final report parsing | Complete |
| 1-2 | Resolution extraction | Complete |
| 1-3 | **Moderator summary extraction** | Complete (RAN3 only) |
| 1-4 | Embedded table extraction | Complete |
| 1-4b | Embedded figure extraction | Complete |
| 1-5 | JSON-LD instance generation | Complete |

## Pipeline

```
Final reports (60 DOCX files)
RAN3#91 through RAN3#132, including bis variants
        │
        ▼
┌─────────────────────────────────────┐
│ 1. Map TOC entries to agenda items  │
│ 2. Build sections                   │
│ 3. Extract decisions                │
│    Agreement / Conclusion / WA     │
│ 4. Extract moderator summaries     │   RAN3 only
│    Pattern: (COMPANY - moderator)  │
│ 5. Extract embedded tables         │
│ 6. Extract embedded figures        │
└─────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────┐
│ JSON-LD output (01_parse_all.py)   │
│ - Resolutions (three types)         │
│ - Moderator summaries              │   RAN3 only
│ - Tables                            │
│ - Figures                           │
└─────────────────────────────────────┘
        │
        ▼
JSON-LD instances (3,257 in six files)
```

## RAN3 Phase-2 parsing behavior

| Item | RAN3 | Evidence |
|------|------|----------|
| Moderator entries | **309 structured Summary nodes** | 1,703 initial scan matches |
| Summary class | **Included** under Tdoc | Covered by CQ4 |
| TDoc reference pattern | **R3-\\d{6}** (six digits) | Observed in input. The matcher also accepts variants described below. |
| bis variants | **bis/Bis/bis-e/-bis** (three variants, case-insensitive) | Observed filenames |
| Heading/TOC exceptions | **#97 lacks a TOC**, #121-bis has 103 TOC entries and 103 headings | See meeting-specific analysis below |
| Heading styles | **Includes toc 2–5, Proposal, Normal5, FP/TH/TT** | Several custom styles present |
| roundNumber | Omitted | Single moderator summary type |
| Meeting range | **RAN3#91–#132** (60 items) | |

> The shared `tdoc_number` matcher in `scripts/tsg/RAN/formal/common/decision_marks.py` reads TDoc references from report text. It accepts spaces after a hyphen and Unicode hyphens. It also recognizes a number without a hyphen when it is bounded by nonalphanumeric characters. It stores matches as `R3-NNNNNN`. No decision reference changed in the 60 RAN3 final reports.

> When an unnumbered heading is at a higher level than its numbered agenda heading or a heading paragraph is empty, its section may lack a parent in the section stack. Its decisions then lose their agenda assignment. `inherit_unnumbered` in `report-parser/agenda_matcher.py` assigns the previous agenda P only when the next agenda N continues within the same agenda: N is a child of P or the next number under the same parent. Leave it UNKNOWN for backward numbering, no following number (such as a recap or annex), or a top-level change such as 11 → 12. RAN3 UNKNOWN sections decreased from 109 to 104. In RAN3#119, two agreements below a Heading 2 about measurement configuration moved to agenda 11.3 (`AGR-119-11.3-004` and `AGR-119-11.3-005`).

## ID rules

### Resolution

```
{TYPE}-{MEETING}-{AGENDA}-{SEQ}
```

| Part | Examples |
|------|----------|
| `TYPE` | `AGR`, `CON`, `WA` |
| `MEETING` | `94`, `121`, `121-bis`, `114bis-e` |
| `AGENDA` | `5.1`, `8.1` |
| `SEQ` | `001`, `002` (three digits) |

`AGR-121-8.1-001` identifies the first agreement under agenda 8.1 at RAN3#121.

### Summary (RAN3 only)

```
SUM-{MEETING}-{AGENDA}-{SEQ}
```

`SUM-124-8.1-001` identifies the first moderator summary under agenda 8.1 at RAN3#124.

## Output files

| File | Instances |
|------|-----------|
| `resolutions_agreements.jsonld` | 2,028 |
| `resolutions_conclusions.jsonld` | 537 |
| `resolutions_working_assumptions.jsonld` | 357 |
| **`summaries.jsonld`** | **309** (RAN3 only) |
| `tables.jsonld` | 24 |
| `figures.jsonld` | 2 |
| **Total** | **3,257** |

## Figure files and per-meeting storage

When several DOCX parts belong to the same captioned figure, keep its Figure ID and primary file path and save the other parts as additional files. The parsed JSON list `more_file_paths` becomes `moreFilePaths` in JSON-LD and the same property on the Neo4j Figure. The primary path remains `file_path` or `filePath`. Figures without extra parts still use the original fields. Uncaptioned figures remain separate by part. These artifacts preserve DOCX media and figure XML, which can be displayed with tools for their individual file formats.

`01_parse_all.py` stages each meeting's parsed JSON and its tables and figures in a temporary directory before replacing its outputs. Parsing or serialization errors leave the existing files in place, and a replacement error restores the old files. If rollback itself fails, inspect the directory named in `GenerationRecoveryError` before retrying. Additional figure paths are rewritten from temporary to final paths.

Replacements are sequential. Do not reparse a meeting while another process reads that meeting's outputs. After a forced stop, check that the JSON and attachments came from the same run. Generate JSON-LD and load Neo4j as separate operations.

## Scripts

| Script | Purpose |
|--------|---------|
| `scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/01_parse_all.py` | Entry point coordinating extraction |
| `scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/report_parser.py` | Parse report structure |
| `scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/toc_parser.py` | Map TOC entries to agenda IDs |
| `scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/agenda_matcher.py` | Match agenda items. Prefer the explicit number in each heading. Compare heading text with the TOC only for unnumbered headings. |
| `scripts/tsg/RAN/formal/common/agenda_number.py` | Agenda number grammar shared by five WGs and used for TOC entries, headings, and leading paragraph text. It accepts a trailing dot (`2.\tGeneral`) or a lowercase suffix on the last segment (`11.4.6a`), but not a range (`4-5`) or list (`8.11, 8.12`). The trailing-dot rule recovered one RAN3 TOC mapping. |
| `scripts/tsg/RAN/formal/common/docx_text.py` | Read text in paragraphs and cells for all five WGs. Preserve body order, including paragraphs in block-level `w:sdt` (`body_paragraphs`). Keep tracked insertions and drop deletions (`final_text`). Table extraction uses the same `iter_blocks` traversal. Text parts come from `doc_fields`; `symbol_fonts` decodes `w:sym`, symbol-font runs, and equation text. Skip field instructions between `begin` and `separate`, including hidden text, equations, and figures. Read a DOC-compatible `QUOTE` equation once at the paired figure via `_field_view`. |
| `scripts/tsg/RAN/formal/common/doc_fields.py` | Correct fields for all five WGs. Restore the original DOC field results in the body, footnotes, and endnotes when LibreOffice recalculated them, and move positioned DOC frames converted to text boxes back into the body flow. Drop field instructions accidentally included in results, field error text such as missing-reference errors, and text with the `vanish` attribute. |
| `scripts/tsg/RAN/formal/common/symbol_fonts.py` | Decode Symbol, Webdings, Wingdings, Wingdings 2, and Wingdings 3 to Unicode for all five WGs. Determine the rendering font from the run's `w:rFonts` and translate the character position using the relevant map (`10 ´ P` → `10 × P`). In `word/fontTable.xml`, use an alternate name (`w:altName`) mapped to a supported font when the original font is unknown (`font_aliases`). See the module header for mapping sources. |
| `scripts/tsg/RAN/formal/common/caption.py` | Parse captions such as `Table 8.1-1: …` for all five WGs. Read past inline `w:br` breaks to the end of the caption and collapse spaces. Use the first text-box paragraph only when the containing paragraph has no text. The same component grammar as TDoc captions accepts annex letters, suffixes, placeholders, and Roman numerals. |
| `scripts/tsg/RAN/formal/common/meeting_slot.py` | Stage the meeting's JSON, tables, and figures before replacement. Restore them if replacement fails. This is shared by all five WGs. A successful reparse replaces the attachment folder, so files with old sequence numbers do not remain. |
| `scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/decision_extractor.py` | Extract resolutions |
| **`scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/summary_extractor.py`** | **Extract moderator summaries (RAN3 only)** |
| `scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/table_extractor.py` | Extract tables |
| `scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/figure_extractor.py` | Extract figures through caption and uncaptioned-unit paths |
| `scripts/tsg/RAN/formal/common/docx_figures.py` | Figure-unit rules shared by five WGs. Provide the `report_units` list and `cover_end` boundary. |
| `scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/models.py` | Data models |

> The [shared symbol-font contract](../../../../build/standards/extraction_policy.md#shared-symbol-fonts) records decoding behavior and previous corpus validation. This page records WG-specific equation, caption, and document observations.

> Report table and figure caption IDs (`caption.TABLE` and `caption.FIGURE`) use the TDoc component grammar. It accepts annex letters, suffixes, placeholders, and Roman numerals, including `Table 6.1.1-x`, `Table A.3-1`, `Table 7.3.1.1.2-5E`, `Table X.12`, and `Figure E-1`. The former digit/dot/hyphen pattern stopped RAN1#111 table `6.1.1-x` at `6.1.1` and put `x` in the title. A spaced dash after a number separates it from the title, so the RAN1#91 CQI table ID is `1`. Across 280 final reports from five WGs, this grammar changed 292 of the 1,846 paragraphs starting with `Table` or `Figure` (RAN1 227, RAN2 4, RAN3 4, RAN4 47, RAN5 10). RAN3 had one table (RAN3#123 `Table I.x`) and three figure labels (RAN3#125bis `Figure 4.X.3.2-1` and `4.X.3.2-2`, RAN3#127bis `Figure 7.x.2-1`). No image directly preceded those three figure labels, so the caption path produced no figures for them (design specification Appendix A [P2-V09]). A caption within the three preceding paragraphs bypasses table heuristics (`table_extractor._detect_caption`). A newly matched caption can shift later `TBL-{meeting}-{SEQ}` IDs and a changed number changes the filename suffix, with dots replaced by hyphens. Reparsed samples RAN3#121bis and RAN3#125bis retained their table outputs. A placeholder followed by a suffix remains a special case, as the RAN4#82bis bandwidth table yields `x.y`. Prose starting with `Table B.2-1` at RAN5#100 can also match. The RAN1#114bis CSI compression label starting with `Figure X` did not match because it lacked a separator.

> Tables whose first-column cells are all TDoc header labels such as `Agenda Item:`, `Source:`, `Title:`, and `Document for:` are document headers. The five WGs share this check in `table_extractor._is_tdoc_header`. The opening self-description table in the RAN5#111 report meets the uncaptioned row, column, and numeric criteria (four rows, two columns, with `2.1` and `RAN5#111`) and was previously extracted as `TBL-111-001`. Captioned tables bypass this filter. It changed no measured RAN1–4 table totals (1,518, 55, 24, and 1,487).

## Running this step

```bash
# Parse all 60 meetings
python3 scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/01_parse_all.py

# Parse only the named meetings
python3 scripts/tsg/RAN/formal/RAN3/phase-2/report-parser/01_parse_all.py --meetings RAN3#124 RAN3#121-bis
```

## File locations

```
ontology/
├── input/tsg/RAN/formal/meetings/RAN3/Final_Report/  # Input: 60 DOCX reports
│
└── output/tsg/RAN/formal/
    ├── parsed_reports/RAN3/                         # 60 report JSON files and _summary_report.json
    ├── tables/RAN3/                                 # Extracted table HTML
    ├── figures/RAN3/                                # RAN3_{meeting}/FIG-{meeting}-{SEQ}.*
    └── instances/phase-2/RAN3/                      # Six JSON-LD files
```

> Figure extraction follows the rules used for RAN1, RAN2, and RAN4. All RAN WGs preserve figures, tables, and equations with source traceability, using RAN1 as the baseline. The former rule required a `Figure N` label or an image of at least 50 KB in a top-level `w:drawing` before the annex. It missed OLE/VML figures such as the embedded Visio drawing in RAN3#126 and extracted zero figures from 60 reports. References of at least 50 KB pointed to one figure hash in `w:object` (OLE) and `w:pict` (VML). All `w:drawing` figures were smaller and lacked a `Figure N` label. The current extractor uses the figure directly above a `caption.FIGURE` match and uncaptioned units from the shared `docx_figures.report_units`. Units include DrawingML/VML, nonequation OLE (Word.Picture or Visio), grouped shapes, canvases, SmartArt, and charts, including those in table cells and text boxes. It has no minimum size. Exclude the cover before `docx_figures.cover_end` and all blocks at or after `annex.block_annex_start`. The cover boundary excludes the 3GPP logo without suppressing equal image hashes elsewhere. Charts are preserved as figures until a chart extractor is available. An uncaptioned unit uses one Figure per part or saves shape-only units as XML. Files are `ontology/output/tsg/RAN/formal/figures/RAN3/RAN3_{meeting}/FIG-{meeting}-{SEQ}.*`. Figures within a decision's `body_blocks` are attached through `hasFigure` in the same way as tables. There were zero OMML and zero OLE equation objects, so there is no equation class here. See design specification Appendix A [P2-V09] for figure totals and unit details.

> Link decision tables using the range of body blocks occupied by the decision. Its `body_blocks` interval begins with the marker and ends before the first paragraph after the decision. It uses the same `docx_text.iter_blocks` indices as table `paragraph_index`. `01_parse_all._embedded_in_decision` creates `hasTable` only for tables in that interval, corresponding to the tables read by `decision_extractor._extract_content`. The previous match on `Table N` references treated a reference to a TS or another TDoc as a report table and retained only the last duplicated number, yielding zero links. Reparsing RAN3#123bis linked each of four BL CR allocation tables to a different decision, including `AGR-123bis-10.1-001`. If the parsed JSON lacks the `body_blocks` field, reparse the meeting before creating JSON-LD. A null value means block indices were unavailable and skips linking.

> Some reports place decisions inside one-row tables beginning with a marker such as `Agreements:`. Body-only paragraph traversal missed them. The extractor checks cells of tables outside all decision bodies using the shared `decision_boxes.box_marks` and the same `decision_marks.decision_spans` rule. It excludes rows with a cell consisting solely of a TDoc number or meeting name, such as TDoc/LS lists or meeting task plans, and excludes annex tables. The prior body paragraph determines the agenda. The table is the single block in `body_blocks`. The current RAN3 output has no boxed decisions. All five matching cells were contribution titles in TDoc list rows and were excluded.

> File paths such as report `docx_path` and table `file_path` are repository-relative (`models.repo_relative`), so moving the checkout does not break them. Readers resolve them against the repository root and still accept older absolute paths. Paths outside the repository, such as a CLI output directory, remain unchanged.

## RAN3-specific cases

### Moderator patterns

The extractor supports two case-insensitive patterns.

1. `(COMPANY - moderator)`, for example `(ExampleCompany - moderator)`.
2. `(moderator - COMPANY)`, for example `(moderator - ExampleCompany)`.

Template placeholders such as `Company Owner` and `Organization` produce `moderator_company = None` (31 cases).

### Reports without a TOC

The parser uses two passes when no table of contents exists.

1. Check Heading/MiniHeading paragraphs for agenda numbers.
2. If none are found, check bold Normal runs for a number followed by a title.

The same condition lets bold Normal paragraphs start sections. In reports with headings, it avoids treating numbered bold body content as section headings. Of the 60 input reports, only #97 lacks a TOC. Its 182 heading paragraphs are sufficient for the first pass. #121-bis has 103 TOC entries and 103 headings.

### Concentration of conclusions

Three meetings account for 468 of 537 conclusions (87.2%) in the recorded JSON-LD.

- RAN3#94: 214
- RAN3#97: 129
- RAN3#93bis: 125

The earlier record counted 214, 132, and 126 for the same meetings (472 total). Early reports used `Conclusion:` often, while meetings after #100 more commonly use Proposal.

### Company matching

The initial parse recorded 12 occurrences each of `Ericsson` and `ERICSSON`. The current loader normalizes a company URI using declared Phase-1 aliases, then links it only to a unique matching `Company.id`. See the [loading guide](step2_neo4j.md#company-matching) for match and miss accounting.

## Related documents

- [Phase-2 overview](README.md)
- [Step-2: Neo4j loading](step2_neo4j.md)
- [Step-3: CQ validation](step3_validation.md)
- [Phase-2 design specification](design-spec/tdoc_ontology_specs(Final_report).md)

## Revision history

| Date | Change |
|------|--------|
| 2026-04-06 | Completed the initial parse (1,869 resolutions, 242 summaries, 36 tables). |
| 2026-04-06 | Generated five JSON-LD files containing 2,147 instances. |
