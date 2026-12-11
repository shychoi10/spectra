# RAN3 Phase 6, Step 1: Parse TDocs and extract document assets

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-6/step1_parsing.md)

Create searchable chunks from DOCX and DOCM files and save material for reviewing tables, figures, and equations. Compare one document's parsed and enriched outputs against the original before expanding the scope.

## Parse and enrich one TDoc

Follow the [shared re-extraction procedure](../../../../../common/process/internal_user_manual.md#single-tdoc-reextract). Set `TDOC_PARSER` to `scripts/tsg/RAN/formal/RAN3/phase-6/tdoc-parser` and use an actual `R3-…` TDoc number. Match the source meeting folder to the `RAN3#…` ID emitted by script 03, then run scripts 03–07 for that document in order.

Parsing and enrichment update local artifacts. Check the Qdrant write scope separately in [Step 2](step2_loading.md).

## Input and document selection

Inputs are under `data/corpus/tsg/RAN/formal/meetings/RAN3/derived/<meeting>/Docs/<TDoc number>/`. Cross-check actual TDoc numbers with the Phase 1 KG before processing.

| Case | Handling |
|---|---|
| File in a nested folder | Search inside folders when there is no immediate document candidate and only archives or auxiliary files are present. |
| Cover sheet bundled with a draft specification | Compare the cover filename, main text candidates, and specification number in the Title field. Read the cover if it is the only choice. |
| DOC and DOCX copies | Compare the text lengths of the converted and distributed copies. On a tie choose the distributed DOCX. Keep the originals. |
| Identical document under different numbers from one meeting | Apply the shared ownership rule to titles and numbers. If an alternative is chosen, record it in `documents.json` so enrichment uses the same file. |
| Other WG or attachment suffix | Record the reason for excluding another WG's numbers. Keep valid attachment numbers as separate IDs. |

The [TDoc body and figures contract](../../../../../reference/scripts/tsg/RAN/formal/common/README.md#tdoc-body-figures) explains the shared rules. Inspect originals and the KG if a choice is unclear.

## Text, tables, figures, and equations

If a converted DOC uses XML recovery, compare section boundaries and text with the original. Input extension matching is case-insensitive, including `.DOCX`.

- Above 10,000 paragraphs, the parser reads XML directly. If recovery handles damaged XML, compare recovered text against the original.
- Small-chunk merges preserve reading order and join distinct section titles with ` / `. To update existing titles, rerun from 03.
- The equation inventory records renderable OMML and decoded OLE in document order. Linear text read from equation images covers a different set than entries in `equations.json`.
- Check the table HTML and figure files and indices alongside the text chunks. For composite figures, review `moreFilePaths` with the original parts and XML.

The [component guide](../../../../../common/process/internal_components.md#document-assets) explains OMML, OLE, linear formulas, LaTeX, and additional inspection of the originals. Preserving an image and interpreting it are separate operations.

## Meeting folders and output IDs

| Example input directory | Parsed meeting ID |
|---|---|
| `TSGR3_130` | `RAN3#130` |
| `TSGR3_93bis` | `RAN3#93bis` |
| `TSGR3_109_e` | `RAN3#109-e` |
| `TSGR3_110-e` | `RAN3#110-e` |
| `TSGR3_109bis-e` | `RAN3#109bis-e` |

Verify the actual folder against the ID emitted by script 03 and pass that ID to scripts 04–07. See [collection scope](../../../../build/standards/data_collection_scope.md) for general meeting naming rules.

## Rerunning and verifying

`--resume` skips previously processed documents. For a changed source or parser, rerun script 03 without `--resume` for the selected number. Finish active jobs before changing code and use only one writer per output directory.

Outputs are under `vectordb/parsed/tdocs/RAN3/<meetingId>/<tdocNumber>/`. Check the text, section titles, token counts, files in the figure and table indices, and equations against their original locations before [Step 2](step2_loading.md). Verify metadata and the scope written to Qdrant at their respective steps.
