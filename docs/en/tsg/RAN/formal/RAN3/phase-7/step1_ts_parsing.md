# Step-1: Parse TS clauses and generate chunks

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-7/step1_ts_parsing.md)

The input is `data/corpus/tsg/RAN/formal/TS/RAN3/source/{specNumber}/`. `ts_release_slots.latest_release` selects the latest release. `body_parts` reads the parts of split documents together. The parser's `TS_SPECS` defines its scope, and `sourceFiles` in `chunks.json` records the inputs actually used.

## Clause and text extraction rules

The Phase-3 parser and this parser share `ts_section_number.py` for numbering, parent clauses, and document order. Repeated clause numbers get a `-dupN` suffix. The parser excludes Foreword, References, Change History, Void, and container clauses. It treats dash-prefixed headings as ASN.1 definition sections and leaves them out of the body collection.

Paragraphs, tables, and captions are stored under `blocks` in document order. The parser uses `docx_text.chunk_text` for the body and table cells, and `final_text` for titles and captions. The shared `heading_styled_role` check handles table and figure captions styled as headings. It does not run heading classification on every ordinary paragraph.

| Element | Parsing result and verification |
|---|---|
| Table | Cell text and document order are preserved. Open the same edition to check merged cells and layout. |
| OMML equation | Read as linear text in the body and table cells. A `lead` separated from a heading does not use this equation path. |
| Equation Editor and MathType objects | Includes readable equation text from an `Equation Native` stream or preview. |
| WMF and EMF equation images | Includes text from recognizable, readable equation graphics. Keeps complex diagrams as figures. |
| Figures, charts, and unreadable equations | Use the related paths and markers to inspect the source. Image meaning and two-dimensional equation layout require viewing the original. |

Shared decoding applies through `docx_text.open_document` and `zip_part`. Documents opened directly via a separate library may lack the same annotations. See the [user manual](../../../../../common/process/internal_user_manual.md#source-assets) for source inspection.

## Splitting rules

| Condition | Action |
|---|---|
| At least 10,000 encoder tokens | Split using the shared function and record in `giantSections` |
| Fewer than 10,000 encoder tokens but above HARD_MAX | Split using the same function and record in `hardMaxSections` |
| Neither condition applies | Store the clause body as one chunk |

`split_giant_section_v2` uses a target of 2,000 tokens, an overlap of 100, and the shared HARD_MAX. Split chunks share the same `sectionId` and use different `chunkIndex` values. `count_tokens` and `tokenCount` use the registered encoder's tokenizer.

## Artifacts and failures

For each specification, `vectordb/parsed/ts/RAN3/{specNumber}/chunks.json` stores specification and release metadata, inputs, statistics, and chunks. The WG directory's `parse_summary.json` summarizes the run. The tool stages and replaces the files individually, rather than using a single transaction for all specification files and the summary.

`05_parse_release_sections.py` writes a plan to update payloads for the newest edition and add embeddings in `release-aware/release_groups.json`. If a selected release cannot be read, it reports the failure and preserves the old plan.

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-7/ts-parser/01_parse_ts_sections.py
python3 scripts/tsg/RAN/formal/RAN3/phase-7/ts-parser/05_parse_release_sections.py
```

Next, [embed and load the chunks](step2_qdrant_loading.md).
