# Step 1 — Parse TS sections and create chunks

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-7/step1_ts_parsing.md)

Read the latest release body from downloaded originals and write `vectordb/parsed/ts/RAN1/{specNumber}/chunks.json`. The output preserves section structure alongside searchable text. A separate script prepares the additional text plan for earlier releases.

## Select inputs

The scope covers 38.201, 38.202, 38.211, 38.212, 38.213, 38.214, 38.215, and 38.291. `ts_release_slots.latest_release` selects the highest body release under `data/corpus/tsg/RAN/formal/TS/RAN1/source/{specNumber}/` and reads split documents through `body_parts`. The matching `derived/{specNumber}/Rel-{N}/` is also checked for converted DOCX files. If both have the same name, the original takes precedence. Check `sourceFiles` for what was actually read.

Inputs come from downloaded originals. A TS without a readable input or resulting chunks causes a failing exit and preserves the existing combined summary. Chunks for earlier specifications in the run can already have been written.

## Process sections and text

The parser shares `scripts/tsg/RAN/formal/common/ts_section_number.py` with Phase 3 to determine section number, order, and parent. Repeated section numbers get a `-dupN` suffix on sectionId. Parsing excludes Foreword, References, and Change History. Void sections and containers without their own text are then excluded from chunking.

Paragraphs, tables, and captions are stored in `blocks` in document order. `docx_text.final_text` reads section titles. The style-aware `ts_search_renderer` reads search text and table and figure captions, including equations and text boxes in paragraphs and table cells.

See the [shared equation extraction rules](../../../../build/standards/extraction_policy.md#shared-equation-text) for equation objects, MathType images, compound EMFs, and UTF-16 mathematical characters. Equation images were observed in body parts from 23 of 38 collected TS DOCX files across all Rel-* editions in `TS/RAN1/source`, including deleted spans and text boxes. The same files had no signed EMFs.

For a `lead` taken from a heading paragraph into the body, `ts_search_renderer.fragment` checks the original span against the search representation and uses that result. The parser reports an error if it cannot associate a fragment with the original text. This review did not count such sentences.

If `docx_text.not_heading` identifies a heading-style paragraph (`HEADING_LEVEL_MAP`) as non-heading text, it does not open a section. Colon-style table captions such as `Table 6.6.5.5.2-1: …` use `TH` and figure captions use `TF`. They are attached to the corresponding table or figure. Other text is read as `Normal`. The rule comes from `heading_styled_role` in `scripts/tsg/RAN/formal/common/docx_text.py`. It did not change any measured RAN1 section text.

> Apply this rule to heading-style paragraphs only. Applying it to every paragraph turns a number-only `TH` paragraph without a colon, such as `Table 4.1-1` in 38.212, into regular text and loses the table.

## Splitting and token counts

| Condition | Processing |
|------|------|
| At least 10,000 actual encoder tokens | Split using the shared splitter and count under `giantSections` |
| Below 10,000 actual tokens but above HARD_MAX | Split using the same function and count under `hardMaxSections` |
| Neither condition applies | Save the section body in one chunk |

The parser calls shared `split_giant_section_v2` with a 2,000-token target, 100 tokens of overlap, and shared HARD_MAX. Split chunks retain their sectionId and use chunkIndex and totalChunks. Shared `count_tokens` sets `tokenCount` using the actual local encoder tokenizer. If the tokenizer is unavailable, the parser reports an error. `embed_local` enforces the encoder limit before loading.

Distinguish the design limits in §3.2 of the specification from token limits in the current run. Current execution follows the table and shared HARD_MAX.

## Saved format and recorded counts

`chunks.json` is an object containing an array.

| Field | Content |
|------|------|
| specNumber | TS number |
| release / sourceFiles | Edition and input files actually read |
| parseDate | Write timestamp |
| stats | Section exclusions, splitting, and chunk counts |
| chunks | chunkId, sectionId, section number, title, hierarchy, text, and measured tokenCount |

The combined report is `vectordb/parsed/ts/RAN1/parse_summary.json`. Earlier files recorded 981 sections, nine Void, 150 containers, 822 chunkable sections, 17 splits by the earlier estimated 10K threshold, 28 splits at the actual cap, and 1,169 chunks. See the [overview](README.md) for specification-level counts. That record is separate from results using the current token computation. This review did not rerun the parser.

## Run

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-7/ts-parser/01_parse_ts_sections.py
python3 scripts/tsg/RAN/formal/RAN1/phase-7/ts-parser/05_parse_release_sections.py
```

The second command writes latest-edition payload updates and additional embedding groups into `vectordb/parsed/ts/RAN1/release-aware/release_groups.json`. The stored plan recorded 822 latest-edition groups, 861 additional groups, and 1,363 additional chunks. Failure to parse a selected release, an empty combined plan, or a duplicate chunkId causes a failing exit and preserves the existing plan.

## Related documents

- [Overview](README.md)
- [Loading](step2_qdrant_loading.md)
- [Design](design-spec/tdoc_vectordb_specs(TS).md)
