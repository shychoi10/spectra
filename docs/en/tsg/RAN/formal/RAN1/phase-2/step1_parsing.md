# Step 1 — Report parsing and JSON-LD generation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-2/step1_parsing.md)

## Overview

Parse final reports (DOCX), extract resolutions, roles, figures, tables, and charts, and convert equations to LaTeX. Export the results as JSON-LD.

## Stage

| Stage | Work | Recorded status |
|-------|------|-----------------|
| 1-1 | Parse final reports | Complete |
| 1-2 | Extract resolutions and roles | Complete |
| 1-3 | Extract figures, tables, and charts | Complete |
| 1-4 | Extract equations and convert OMML to LaTeX | Complete |
| 1-5 | Generate JSON-LD instances | Complete |

## Pipeline

```text
61 final reports (DOCX)
  1. Match the table of contents to agenda items
  2. Build sections
  3. Extract decisions
  4. Extract roles
  5. Extract figures by caption or figure unit, tables as HTML, and charts as OOXML
  6. Convert OMML equations to LaTeX
     - content keeps [EQUATION] markers
     - contentWithEquations keeps inline LaTeX
    ↓
Generate JSON-LD with 01_generate_jsonld
  - Three resolution types
  - Two role types and evidence for their agenda placement
  - Three embedded-object types
    ↓
46,200 JSON-LD instances in nine files in the recorded build
```

## Resolution ID format

```
{TYPE}-{MEETING}-{AGENDA}-{SEQ}
```

| Field | Meaning | Example |
|-------|---------|---------|
| `TYPE` | Resolution type | `AGR`, `CON`, `WA` |
| `MEETING` | Meeting number | `100`, `112` |
| `AGENDA` | Agenda item number | `5.1`, `9.1.1` |
| `SEQ` | Three-digit sequence number | `001`, `002` |

`AGR-112-7.2-001` is the first Agreement under agenda item 7.2 at RAN1 #112.

A Resolution ID identifies the original occurrence of a decision. If a reparse finds the same source paragraph, block, decision type, and subject but corrects only the agenda placement, retain the ID and correct `resolutionBelongsTo`. The current extractor compares occurrences with `report_decision_identity.preserve_decision_ids`.

## Registered agenda and report placement

Summary and SessionNotes use the same document identity as the corresponding TDoc. `belongsTo` comes from the primary agenda item in the Phase 1 TDoc list. `reportedUnderAgenda` records where the report actually discusses that document. Repeated mentions in another meeting or under another item retain separate source occurrences. Preserve multiple topic numbers as recorded in a role heading.

Determine report placement from the heading hierarchy, parent context, and corresponding table-of-contents hierarchy. Disambiguate repeated headings under the same parent agenda item. If the table of contents is missing only the parent row, resolve it when all actual direct children before the next peer or ancestor heading point to the same numbered parent. For an unnumbered subtopic, record the enclosing agenda item supported by the source.

Each placement's `EvidenceAssertion` links the source SHA with `EvidenceFragment` entries for the actual heading, table of contents, and paragraph where the document appears. `01_generate_jsonld.py --roles-only` and `02_load_roles.py` validate the two agenda relationships and their evidence against the same generation of the source. If the TDoc list has no document registered under a parent agenda, supplement the Phase 1 reference nodes using `agenda_source_supplements.json`, based on the heading and table of contents. The original XLSX remains intact.

Use `report-parser/reconcile_agendas.py --out <path> [--apply]` and `neo4j/reconcile_agenda_placements.py --out <path> --include-authored [--apply]` to correct existing outputs. They retain input SHAs and the complete previous state and verify the change scope with file compare-and-swap checks and before/after transaction comparisons.

## Equation handling (Spec §3.1 and §8)

Store Office Math Markup Language (OMML) equations from final reports in two forms.

| Field | Format | Use | Example |
|-------|--------|-----|---------|
| `content` | `[EQUATION]` marker | Search through Text-to-Cypher | `value of [EQUATION]` |
| `contentWithEquations` | Inline `$LaTeX$` | Generated answers and UI rendering | `value of $N_{RB}$` |

Copy the equation paragraph, using `docx_text.drawn_math` to replace symbol font characters with their display equivalents. `equation_converter.EquationConverter` writes a temporary DOCX and runs Pandoc to produce LaTeX. For an equation OLE object with a ProgID starting with `Equation.` or an `Equation Native` stream, use the linear text from `ole_equation` rather than converting it to LaTeX.

> Build `contentWithEquations` with `build_text_with_latex` from the exact block range used for `content`: the marker line, body paragraphs, and tables, or the body of a boxed decision. Changing that range in only one path can produce two fields about different decisions. Make corresponding changes in `_extract_content`, `_build_content_with_equations`, and `_box_content_with_equations`. Only create the rendered field if `docx_text.has_math` finds OMML or a readable equation OLE object, including inside table cells. `table_text_with_latex` converts the cell equations as a separate batch because cell paragraphs have no body paragraph index. The decision extractor passes standard-library `xml.etree` elements, so only tables containing equations are reopened with lxml. Text for equation OLE objects and MathType equation images (`w:drawing`, `w:pict`, `docx_text.equation_images`) is annotated through `docx_text.open_document` and `docx_text.zip_part` via `ole_equation.annotate` and `annotate_pictures`. Unreadable objects or images, and documents opened without those annotations, retain the `[EQUATION]` marker in both fields. `zip_part` also reads image units when there is no OLE object. This matters for the three RAN2, one RAN3, and eight RAN4 reports that contain equation images only. A composite EMF in which the equation forms part of body text, a table, or a diagram remains a figure (`[FIGURE]`) even if it has an equation signature. `metafile_text.composite` distinguishes this case. In the recorded inputs, five RAN1 reports had ten signature-bearing EMFs, six of them composites across three reports. Remove notes first and leave the rendered field as `None` if its text equals `content`.

## Output files

The table records a previous build. The parser exported 33,217 resolutions, roles, and embedded objects, and 12,983 role-placement evidence nodes. The separate disposition layer generated `decision_dispositions.jsonld` and `resolutions_document_dispositions.jsonld` for decisions that apply to source documents.

| File | Instances | Size |
|------|-----------|------|
| `resolutions_agreements.jsonld` | 22,094 | 23,642,415 bytes |
| `resolutions_conclusions.jsonld` | 2,824 | 1,889,827 bytes |
| `resolutions_working_assumptions.jsonld` | 938 | 998,615 bytes |
| `summaries.jsonld` | 3,710 | 1,592,545 bytes |
| `session_notes.jsonld` | 721 | 314,151 bytes |
| `role_agenda_evidence.jsonld` | 12,983 | 10,073,622 bytes |
| `figures.jsonld` | 1,411 | 399,433 bytes |
| `tables.jsonld` | 1,518 | 538,095 bytes |
| `charts.jsonld` | 1 | 42,918 bytes |
| **Total** | **46,200** | **39,491,621 bytes** |

## Figure files and per-meeting output

When the caption-based extractor finds several DOCX parts belonging to one figure, it retains the existing Figure ID and primary file path and saves the other parts separately. The parsed JSON stores the extra paths in `more_file_paths`. JSON-LD and the Neo4j Figure use `moreFilePaths`. The main path remains `file_path` or `filePath`, respectively. Figures without additional parts still use those original fields, and the parser continues to create one Figure per part for uncaptained figures. This preserves DOCX media parts and figure XML. Use a viewer that understands the file format.

`01_parse_all.py` prepares one meeting's JSON, tables, figures, and charts in a temporary directory and then replaces the existing outputs for that meeting. It preserves the old files if parsing or serialization fails and restores them if replacement fails. If recovery also fails, `GenerationRecoveryError` records the temporary directory. Inspect it before retrying. The parser rewrites additional figure paths from the temporary location to the final one.

Replacement happens one file at a time. Keep readers of a meeting's output paused while reparsing that meeting. After a forced stop, check that the JSON and its attachments came from the same run. Generate JSON-LD and load Neo4j as separate steps afterward.

## Scripts

| Script | Purpose |
|--------|---------|
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/01_parse_all.py` | Run the report parser. |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/report_parser.py` | Read the report structure. |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/toc_parser.py` | Map the table of contents to agenda items. |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/agenda_matcher.py` | Prefer the number explicitly written in the heading. Match its text against the table of contents only when the title has no number. |
| `scripts/tsg/RAN/formal/common/agenda_number.py` | Read agenda numbers in the table of contents, headings, and paragraph starts across all five WGs. Accept a trailing dot (`2.\tGeneral`) and a lowercase suffix (`11.4.6a`). Ranges (`4-5`) and lists (`8.11, 8.12`) are outside the grammar. The old trailing-dot behavior missed RAN1's ten RAN1-122b top-level items. |
| `scripts/tsg/RAN/formal/common/docx_text.py` | Read paragraphs and table cells across all five WGs. `body_paragraphs` follows document order, including paragraphs in block-level `w:sdt` elements. `final_text` includes tracked insertions and omits tracked deletions. Table and figure extraction share `iter_blocks`. Text parts first go through `doc_fields`. `symbol_fonts` resolves the visible glyphs for `w:sym`, symbol-font runs, and equations. `_field_view` skips text, equations, and images in the field instruction range from `begin` to `separate`, since Word does not display them. It reads a .doc-compatible `QUOTE` equation once, at the associated equation picture. |
| `scripts/tsg/RAN/formal/common/doc_fields.py` | Repair fields across all five WGs. For the body, footnotes, and endnotes, restore the original .doc values of fields recalculated by LibreOffice and move converted text boxes from .doc frames back into the body. Remove field instructions misplaced in result ranges, unresolved-reference error text, and characters marked `vanish`. |
| `scripts/tsg/RAN/formal/common/symbol_fonts.py` | Normalize Symbol, Webdings, Wingdings, Wingdings 2, and Wingdings 3 to Unicode across all five WGs. Find the display font in a run's `w:rFonts` and map its character slot (for example, make sure the multiplication glyph becomes ×). `font_aliases` reads a font's `w:altName` from `word/fontTable.xml` when that alternate name identifies a supported symbol font. See the module header for the mapping sources. |
| `scripts/tsg/RAN/formal/common/caption.py` | Detect table and figure captions across all five WGs. Continue through `w:br` breaks to the end of the caption paragraph and collapse whitespace. Check the first text-box paragraph only if the outer paragraph has no text of its own. The ID grammar is shared with TDoc caption extraction and supports appendix letters, letter suffixes, placeholders, and Roman numerals (see below). |
| `scripts/tsg/RAN/formal/common/meeting_slot.py` | Prepare per-meeting JSON, table, figure, and chart outputs in a temporary directory and recover the previous files if replacement fails. Successful reparsing replaces the entire attachment directory, so older sequence-numbered files do not remain. Shared by all five WGs. |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/decision_extractor.py` | Extract resolutions. |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/role_extractor.py` | Extract roles. |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/figure_extractor.py` | Extract captioned figures and eligible figure units in the body. See below. |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/table_extractor.py` | Extract tables. |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/chart_extractor.py` | Extract charts. |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/equation_converter.py` | Convert OMML to LaTeX with Pandoc. Since Pandoc does not read the symbol fonts, pass a copy with the display glyphs normalized using `docx_text.drawn_math`. |
| `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/models.py` | Define the parser data models. |
| `scripts/tsg/RAN/formal/RAN1/phase-2/ontology/01_generate_jsonld.py` | Generate JSON-LD. |

> See the [shared symbol-font contract](../../../../build/standards/extraction_policy.md#shared-symbol-fonts) for the glyph-reading rules and previous corpus checks. Equation, caption, and source-document observations for this WG are recorded here.

> Caption IDs (`caption.TABLE` and `caption.FIGURE`) follow the same single-clause numbering grammar as TDoc captions. Examples include `Table 6.1.1-x`, `Table A.3-1`, `Table 7.3.1.1.2-5E`, `Table X.12`, and `Figure E-1`. The older numbers-and-punctuation grammar truncated the RAN1 #111 ID `6.1.1-x` at `6.1.1` and assigned the suffix to the caption text. A dash surrounded by spaces separates the identifier and text, as with Table 1 at RAN1 #91. Of 1,846 paragraphs starting with `Table` or `Figure` in 280 final reports across five WGs, this rule changed the recognized ID in 292 (RAN1: 227, RAN2: 4, RAN3: 4, RAN4: 47, RAN5: 10). Of the 227 RAN1 changes, 223 were tables and four were figures. `table_extractor._detect_caption` accepts a table when its caption is within the preceding three paragraphs, without applying uncaptained-table heuristics. Recognizing an additional table in this way shifts the sequential IDs `TBL-{meeting}-{SEQ}` for subsequent tables by one. A changed caption number also changes the filename suffix, which uses hyphens in place of dots. In a reparse of four sample meetings, RAN1 #97 gained one table tied to Table X (21 became 22), and the IDs of 19 subsequent tables moved by one. Caption changes affected 25 tables at #111 (including 19 with Table 6.1.1-x), 13 at #97, and two at #116. #91 stayed the same. The grammar stops before a suffix after a placeholder, so `x.y-z` at RAN4 #82bis yields `x.y`. It can also read an ID at the start of a prose sentence, as with Table B.2-1 at RAN5 #100. The RAN1 #114bis Figure X line does not count as a caption because it has no delimiter after the number.

> `table_extractor._is_tdoc_header` excludes tables with only TDoc header labels in the first column (`Agenda Item:`, `Source:`, `Title:`, and `Document for:`). This is shared across all five WGs. Uncaptioned header tables can meet the size and number-content heuristics: the first table in the RAN5 #111 final report has four rows, two columns, and values such as `2.1` and `RAN5#111` and was once assigned `TBL-111-001`. Captioned tables bypass this check. A recount found no such tables excluded from the current RAN1–4 outputs (1,518 tables for RAN1, 55 for RAN2, 24 for RAN3, and 1,487 for RAN4).

> The report `docx_path`, table and figure `file_path`, and chart `chart_path` are relative to the repository root via `models.repo_relative`. Consumers resolve them against that root, so moving the repository preserves their meaning. Existing absolute paths still work. Paths outside the repository, such as an external output directory supplied on the command line, are stored as given.

> `figure_extractor.py` has two extraction paths. The first finds figures in the body or table-cell element immediately before its `Figure N:` caption. The second uses all eligible figure units in the body through `docx_figures.report_units`: DrawingML, VML, non-equation OLE such as Visio, groups, drawing canvases, SmartArt, and chartex, including units inside cells and text boxes. No minimum file size applies. A 50 KB minimum would drop small uncaptained figures and figures outside top-level DrawingML `a:blip` elements, such as VML, OLE, groups, canvases, and figures in cells. The parser excludes units before `docx_figures.cover_end` to filter the 3GPP logo. A hash-based logo filter would also remove repeated figures in meeting bodies. Equation pictures, equation OLE objects, isolated shapes, and text boxes are not figure units by themselves. Both paths stop at the first annex block (`annex.block_annex_start`). The second path skips figures the first already found by top-level block index and relationship ID, and leaves chart-only DrawingML units to the chart extractor. Uncaptioned units yield one Figure per part. If a unit is made only of shapes without a separate part, the extractor saves its XML as a `.xml` file. The recorded output included 1,411 figures across all 61 meetings, with 15 from captions and 1,396 from structure (1,134 PNG, 184 EMF, 55 GIF, 33 JPEG, three XML, and two WMF files). Of these, the builder linked 1,297 figures to 392 decisions with `hasFigure` because the figures fell inside the decision body blocks.

> Tables, figures, and charts link to decisions based on their physical location in the decision body. A decision's `body_blocks` is a half-open range beginning at the marker block and ending before the first block beyond its body. Object `paragraph_index` values use the same `docx_text.iter_blocks` numbering. `_find_embedded_refs` in `scripts/tsg/RAN/formal/RAN1/phase-2/ontology/01_generate_jsonld.py` creates `hasTable`, `hasFigure`, and `hasChart` only when the object index is in range. These are the same tables `decision_extractor._extract_content` reads for the body. The former numbering rule compared mentions such as `Table N` with the caption numbers of objects in the same meeting report, even when they cited a TS, TR, or another TDoc or several report objects shared the same number. For example, decision `AGR-111-9.7.1-002` cited Table 6.1.1-x within a TR 38.864 proposal and was linked to all 19 report tables with that caption number (`TBL-111-013` to `TBL-111-031`), although the body contained only `TBL-111-013`. The numbering rule yielded 865 `hasTable` and four `hasFigure` links overall. It linked 115 tables to multiple decisions (up to 18), placed 323 of 347 links at RAN1 #111 outside the decision bodies, and missed 11 in-scope tables without captions. Reparsing RAN1 #111 with block-based matching yielded 36 table links with one decision per linked table. The three unlinked tables were the header before the first decision (`TBL-111-001`) and two tables below paragraphs without a decision marker (`TBL-111-036` and `TBL-111-037`). A paragraph mentioning an annex is not necessarily an annex heading. `annex.is_annex_heading` keeps ordinary mentions, such as an Annex A.3 mention in a proposal, inside the body. Fixing this changed decision `AGR-111-9.5.2.2-010` from 85 characters and range `[5189, 5192)` to 3,309 characters and `[5189, 5198)`, restoring the link to `TBL-111-012`. If old parsed JSON has no `body_blocks` field, the generator stops. Reparse that meeting first. A null value means there was no block map, so the generator does not link the objects.

## File locations

```text
ontology/
├── schema/
│   └── tdoc-ontology.ttl              # Current integrated schema
│
└── output/tsg/RAN/formal/
    ├── instances/phase-2/RAN1/        # Parser and role-evidence JSON-LD, plus disposition outputs
    ├── parsed_reports/RAN1/           # Per-meeting parsed JSON and summary
    ├── figures/RAN1/                  # Extracted figures
    ├── tables/RAN1/                   # Extracted HTML tables
    └── charts/RAN1/                   # Extracted OOXML charts
```

These files are generated locally after parsing and converting the meetings in scope. The instance and file counts above describe an earlier build. Check the output and summary for your own meeting selection.

## Bug fixes

### Ontology terminology (Decision to Resolution)

- `tdoc:Decision` became `tdoc:Resolution`.
- `tdoc:decisionId` became `tdoc:resolutionId`.
- `tdoc:decisionBelongsTo` became `tdoc:resolutionBelongsTo`.

### Parser fixes

1. Added `DECISION_PATTERNS_INLINE` to detect inline Agreements.
2. Skipped table-of-contents paragraphs with style `toc` so they no longer mark the start of the annex.
3. Standardized parser input on `.docx`. The Phase 10 conversion step repackages macro-enabled documents as `.docx`, so the unused path that opened a DOCM ZIP directly was removed.

## Initial UNKNOWN rates

| Data type | UNKNOWN rate | Cause |
|-----------|--------------|-------|
| Resolution | 0.1% | The parser could not assign a section position. |
| Session Notes | 3.0% | The parser missed the `Agenda Item X.X` form. |
| FL or Moderator Summary | 80–97% | The source had no agenda number. |

These figures come from the first build, when mapping mostly relied on numbers in role paragraphs. The current placement rule also uses heading and table-of-contents hierarchy and context alongside Phase 1 registration. Validate the primary agenda, report placement, and enclosing item for unnumbered subtopics separately. The local run records the denominator and before/after source SHAs in the placement review file `logs/common/RAN1/verification/ontology-system-review/cq-shortfall-followup/role_agenda_source_adjudication.json` and the correction's `status.json` and `file_journal.json`. These are generated locally and not shipped.

## Change log

| Date | Change |
|------|--------|
| 2026-01-21 | Completed the initial parse (24,114 decisions). |
| 2026-01-21 | Fixed table-of-contents annex handling and inline patterns. |
| 2026-01-21 | Corrected DOCM handling (recorded change: +1,478 to 24,400). |
| 2026-01-21 | Changed the specification term from Decision to Resolution. |
| 2026-01-29 | Added OMML-to-LaTeX conversion. |
| 2026-01-29 | Added embedded-object extraction (119 figures, 1,374 tables, one chart). |
| 2026-01-30 | Embedded objects increased the instance count from 28,432 to 29,926. |
