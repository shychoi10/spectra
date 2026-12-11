# RAN3 Phase 9, Step 1: Parse TRs

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-9/step1_tr_parsing.md)

`scripts/tsg/RAN/formal/RAN3/phase-9/tr-parser/01_parse_tr_chunks.py` selects the main DOCX from the current input directory. It maps `targetRelease` and `trStatus` in the Phase 5 `tr_documents.json` to chunk fields `release` and `status`.

## Sections and body text

The shared `docx_pick` helper filters out TDoc drafts beginning with `R3-` and files with `_rm.` in their names. It retains the selection order and extension case rules. The parser has an annex-merging entry point, while the existing design assumes no separate annex files in this document scope.

The parser reads Heading 1 through 7 and annex levels 8 and 9. It uses `ts_section_number` for section numbering, order, and hierarchy, and includes the unnumbered Introduction. It excludes the Foreword, 2 References, 3 Definitions/Abbreviations, and Change History. The number-based patterns leave subsections under 3 References and 4 Definitions in TR 38.760-3 in scope. Review re-entry under References and when the parser clears its Definitions state.

Paragraphs, tables, captions, and text-box content are combined in document order after excluding void and container sections. `docx_text.chunk_text` includes body and cell formulas, while the title field `final_text` omits formulas. Formulas in text split off from a heading, XML wrappers, and table-only void sections remain review points.

The parser renders OMML and readable OLE or MathType formulas as linear text in paragraphs and cells. It treats complex diagrams as figures. [Open the same edition of the original document](../../../../../common/process/internal_user_manual.md#source-assets) to check two-dimensional formula layout, image meaning, and merged-cell structure. The shared `heading_styled_role` helper identifies table and figure captions formatted as headings.

## Chunking and output

The large-section branch starts at an estimate of 10,000 tokens, calculated as characters divided by four. It targets 2,000 tokens with an overlap of 100. Small unsplit sections retain short chunks because this path does not apply a 50-token minimum.

For each section, `generate_chunks` uses `enforce_hard_max` to enforce a 6,500-token encoder limit and writes the final `tokenCount`. IDs use `{TR}-{section number}-001`, with an additional ordinal on fragments produced by the hard-limit split.

The outputs are `vectordb/parsed/tr/RAN3/{TR}/chunks.json` and `parse_summary.json`.

Missing inputs or a selected TR yielding no chunks cause a failed exit. The parser writes report files and the overall summary separately. After a failure, inspect already completed reports and the previous summary before rerunning. The main entry point configures logging.

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-9/tr-parser/01_parse_tr_chunks.py
```

## Related documentation

- [Overview](README.md)
- [Parsing](step1_tr_parsing.md)
- [Loading](step2_qdrant_loading.md)
- [Validation](step3_validation.md)
- [Design specification](design-spec/tdoc_vectordb_specs(TR).md)
