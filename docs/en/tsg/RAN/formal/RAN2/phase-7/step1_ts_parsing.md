# RAN2 Phase 7 Step 1 — Parse TS sections

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-7/step1_ts_parsing.md)

`ts-parser/01_parse_ts_sections.py` reads specifications listed in its `TS_SPECS`. It selects the latest release through `ts_release_slots.latest_release` and reads split document files together through `body_parts`. The `release` and `sourceFiles` fields in each specification's `chunks.json` record the editions and files actually read.

## Sections and text

The shared `ts_section_number.py` helper determines the section number, parent section, and document order. Repeated section numbers get `-dupN` suffixes. Foreword, References, Change History, Void and container sections, and ASN.1 definition sections marked by dash headings are excluded from general text chunks.

The parser processes paragraphs, tables, and captions in document order. It reads section titles with `docx_text.final_text` and reads searchable text, table cells, and captions with the style-aware `ts_search_renderer`. Captions can include linear text from OMML and equation objects. For a table caption saved as a Heading, `heading_styled_role` recognizes the paragraph's actual role. The renderer does not apply this check across all table paragraphs.

The [extraction policy](../../../../build/standards/extraction_policy.md) explains how to handle OMML and OLE/MathType equations, figures, and tables and how to check the original. Figure paths and equation notation help readers find the original. A figure path does not indicate that the image was interpreted as text.

## Splitting and output

| Condition | Handling |
|---|---|
| At least 10,000 encoder tokens | Split and count under `giantSections` |
| Under 10,000 tokens but above `HARD_MAX` | Split and count under `hardMaxSections` |
| Other sections | Keep the section text in one chunk |

`split_giant_section_v2` takes a target of 2,000 tokens, 100 tokens of overlap, and the shared `HARD_MAX`. Both `count_tokens` and `tokenCount` use the registered encoder's tokenizer. Chunks from the same split section share a `sectionId` but have different `chunkIndex` values.

`vectordb/parsed/ts/RAN2/{specNumber}/chunks.json` contains the edition, input files, statistics, and chunks. `parse_summary.json` in the WG directory contains the combined summary. Check that your inputs match the scope in that summary.

```bash
python3 -B scripts/tsg/RAN/formal/RAN2/phase-7/ts-parser/01_parse_ts_sections.py
python3 -B scripts/tsg/RAN/formal/RAN2/phase-7/ts-parser/05_parse_release_sections.py
```

The second command writes the latest-layer payload updates and plans for adding earlier text to `release-aware/release_groups.json`. If a target release cannot be read, the command fails and preserves the existing plan. Next, [load the chunks into Qdrant](step2_qdrant_loading.md).
