# RAN5 Phase 6, Step 1 — Parse TDocs and extract source elements

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-6/step1_parsing.md)

Turn DOCX and DOCM body text into search chunks and store material for checking tables, figures, and equations. Compare parsing and enrichment results for one document with the original before expanding the scope.

## Parse and enrich just one TDoc

Follow the [shared procedure for re-extracting a single document](../../../../../common/process/internal_user_manual.md#single-tdoc-reextract). Set `TDOC_PARSER` to `scripts/tsg/RAN/formal/RAN5/phase-6/tdoc-parser` and use the actual `R5-…` TDoc number. Confirm that the original meeting directory matches the `RAN5#…` ID printed by Step 03. Then run Steps 03–07 sequentially for the same document.

Verified Word files in the supplemental source registry use the same document number selection and completion criteria.

Parsing and enrichment update local outputs. Check the [Step 2 loading guide](step2_loading.md) separately for the scope of changes to Qdrant.

## Inputs and document selection

The input directory is `data/corpus/tsg/RAN/formal/meetings/RAN5/derived/<meeting>/Docs/<TDoc number>/`. Check the actual document number against the Phase 1 knowledge graph before processing.

| Case | Handling |
|---|---|
| Document in a subdirectory | Search nested directories when there is no direct candidate and the directory contains only ZIP or auxiliary files. |
| Bundle with a cover and a draft specification | Compare the cover filename, body candidates, and the specification number in the Title field. Read the cover itself when it is the only candidate. |
| DOC and DOCX copies of one document | Compare body character counts in the converted and distributed copies. Prefer the distributed DOCX when the counts match. Preserve the originals. |
| Identical documents under different numbers in the same meeting | Check the titles and numbers against the shared ownership rule. When a substitute is confirmed, record it in `documents.json` so later enrichment reads the same file. |
| Another WG’s number or an attachment suffix | Record why a number issued by another WG is excluded. Keep a valid attachment number as a separate identifier. |

See the [TDoc body and figure contract](../../../../../reference/scripts/tsg/RAN/formal/common/README.md#tdoc-body-figures) for the full shared rules. If the selection evidence is ambiguous, first check the original document and graph data.

## Body text, tables, figures, and equations

Compare the CR form’s `Text Proposal` with the actual proposed changes. When using the fallback extraction path that reads the form table for the body, distinguish the reason and summary from the change text.

- Documents with more than 10,000 paragraphs use direct XML parsing. If recovery for malformed XML is used, compare the recovered body with the original.
- When merging small chunks, preserve body order and keep distinct section titles joined by ` / `. To update titles in existing chunks, reparse starting with Step 03.
- The equation inventory records visible OMML and decoded OLE equations in document order. Linear text extracted from an equation image and the equations listed in `equations.json` have different coverage.
- Check table HTML, figure files and indexes, and body chunks together. For composite figures, also check `moreFilePaths` and the original parts and XML.

See the [component guide](../../../../../common/process/internal_components.md#document-assets) for the distinctions between OMML, OLE, linear equations, and LaTeX, and for ways to inspect the original. Saving a figure file is separate from analyzing its image content.

## Meeting directories and output IDs

| Example input directory | Parsed meeting ID |
|---|---|
| `TSGR5_76_Berlin` | `RAN5#76` |
| `TSGR5_86_Electronic` | `RAN5#86-e` |
| `TSGR5__101_Chicago` | `RAN5#101` |
| `TSGR5__112_Maastricht` | `RAN5#112` |

Compare the actual directory with the ID printed by Step 03. Pass that ID to Steps 04–07. See the [collection scope guide](../../../../build/standards/data_collection_scope.md) for the general meeting-name rules.

## Rerunning and checking results

`--resume` skips documents that were already processed. If the original or parser has changed, rerun the selected document from Step 03 without `--resume`. Finish the running job before applying new code and avoid having multiple jobs write to the same output directory at once.

Results are in `vectordb/parsed/tdocs/RAN5/<meetingId>/<tdocNumber>/`. Check the body, section titles, token counts, the actual files referenced in the table and figure indexes, and the original positions of equations. Then proceed to [Step 2](step2_loading.md). The later stages check the scope of metadata and Qdrant changes separately.
