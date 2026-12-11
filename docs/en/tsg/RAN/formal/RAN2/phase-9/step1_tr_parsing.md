# RAN2 Phase 9 Step 1 — Parse TRs

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-9/step1_tr_parsing.md)

`scripts/tsg/RAN/formal/RAN2/phase-9/tr-parser/01_parse_tr_chunks.py` reads the input directory for each latest-edition TR. It copies `targetRelease` and `trStatus` from the Phase 5 `tr_documents.json` metadata into `release` and `status`.

## Choose files and sections

The parser selects one body DOCX and does not merge a separately stored Annex. It sorts regular files with a case-insensitive `.docx` extension by name and excludes TDoc drafts beginning with `R2-`. If any body candidates remain, shared `docx_pick` excludes cover sheets. It drops a revision-marked (`rm`) copy when a clean (`cl`) copy of the same name exists, and keeps unmatched revision-marked candidates. It prefers a name containing `_cl.` and otherwise takes the first remaining file.

The parser recognizes Heading 1 through Heading 7. It treats Heading 8 and Heading 9 as Annex headings. Shared `ts_section_number` defines section numbering, order, and hierarchy. Introduction is included as an unnumbered section. Foreword, References, Definitions, and Change History have dedicated exclusion paths. Re-entry below References and clearing the Definitions state at level 1 are cases to check.

For sections other than void and container sections, it combines paragraphs, tables, captions, and text boxes in document order. Equations are read through `docx_text.chunk_text` in body text and table cells and `final_text` in headings.

See the [shared equation extraction rules](../../../../build/standards/extraction_policy.md#shared-equation-text) for OLE and MathType, equation images versus compound EMFs, and UTF-16 surrogate pairs. The RAN2 development sample included eight TR input DOCX files (`ontology/input`) and 11 acquired DOCX files (`TR/RAN2/source`). None contained a non-OLE MathType equation image or an EMF with a MathType signature. This describes that sample only.

A paragraph with a heading style (`HEADING_LEVEL_MAP`) is excluded from the section structure when `docx_text.not_heading` identifies it as non-heading text. A table caption with a colon, such as `Table 6.6.5.5.2-1: …`, is treated as `TH`. A figure caption is treated as `TF`. The parser attaches them to their tables or figures and reads other non-heading paragraphs as `Normal` body text. The decision uses `heading_styled_role` in `scripts/tsg/RAN/formal/common/docx_text.py`. It did not change any chunks in the sampled RAN2 TRs.

> Apply this rule to heading-style paragraphs only. Applying it to all paragraphs turns a `TH` paragraph that has only a number and no colon, such as `Table 4.1-1` in 38.212, into normal text and loses the table.

## Chunks and limits

When the character count divided by four estimates at least 10,000 tokens, split at paragraph boundaries with a target of 2,000 tokens and 100 of overlap. The current short-part merge rules still apply. An unsplit small section does not have a 50-token minimum.

`generate_chunks` calls `enforce_hard_max` for each section to keep it within 6,500 tokens. Output writing, release generation, and Phase 11 use that same function. Chunk positions are scoped to each section.

## Outputs and observations

The outputs are `vectordb/parsed/tr/RAN2/{TR}/chunks.json` and `parse_summary.json`.

The table shows observations from development. On your PC, compare your selected inputs, parse outputs, and database.

| TR | File chunks | Unique sections | Qdrant latest | Qdrant earlier releases |
|---|---:|---:|---:|---:|
| 38.744 | 45 | 45 | 45 | 0 |
| 38.804 | 79 | 79 | 79 | 0 |
| 38.822 | 273 | 159 | 268 | 8 |
| 38.825 | 50 | 50 | 50 | 0 |
| 38.832 | 28 | 28 | 28 | 0 |
| 38.835 | 64 | 50 | 65 | 0 |
| 38.836 | 64 | 64 | 64 | 0 |
| 38.874 | 93 | 93 | 93 | 0 |

The sample had zero duplicate IDs, empty bodies, or missing required string fields. The current parser exits 1 if no input directories or readable DOCX files are available. It configures logging at runtime, not when imported.

```bash
python3 scripts/tsg/RAN/formal/RAN2/phase-9/tr-parser/01_parse_tr_chunks.py
```

## Related documents

- [Overview](README.md)
- [Parsing](step1_tr_parsing.md)
- [Loading](step2_qdrant_loading.md)
- [Validation](step3_validation.md)
- [Design requirements](design-spec/tdoc_vectordb_specs(TR).md)
