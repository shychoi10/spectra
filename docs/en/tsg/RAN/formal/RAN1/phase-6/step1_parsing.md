# RAN1 Phase 6 Step 1 — Parse TDocs and extract document assets

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-6/step1_parsing.md)

Turn DOCX and DOCM text into search chunks and save material for checking tables, figures, and equations. Compare the parsing and enhancement outputs for one TDoc with the original before expanding the scope.

## Parse and enhance one TDoc

Follow the [shared single-document re-extraction workflow](../../../../../common/process/internal_user_manual.md#single-tdoc-reextract).
Set `TDOC_PARSER` to `scripts/tsg/RAN/formal/RAN1/phase-6/tdoc-parser` and use the actual
`R1-…` TDoc number. Check the source meeting folder against the `RAN1#…` ID from script 03,
then process the same document through scripts 03 to 07 in order.

Parsing and enhancement update the local outputs. Check what will be written to Qdrant separately in the [Step 2 loading guide](step2_loading.md).

## Inputs and document selection

The input is `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/<meeting>/Docs/<TDoc number>/`. Before processing, compare the actual number with the Phase 1 knowledge graph.

| Case | Selection |
|------|-----------|
| Document inside a subfolder | Search inside the folder when there is no direct candidate and only ZIP or supporting files appear at the top level. |
| Cover sheet packaged with a draft specification | Compare the specification numbers in the cover sheet name, the document body candidate, and the Title field. Read the cover sheet if it is the only candidate. |
| DOC and DOCX copies of the same document | Compare the text character counts in the converted and published copies. Choose the published DOCX if they match and retain the original files. |
| An identical document appears under different numbers in the same meeting | Use the shared ownership check to compare the title and number. Once a replacement is confirmed, write `documents.json` so later enrichment reads the same document. |
| Another working group's number or an attachment suffix | Record why another working group's number was excluded. Keep a valid attachment number as a separate identifier. |

See the [TDoc body and figure processing rules](../../../../../reference/scripts/tsg/RAN/formal/common/README.md#tdoc-body-figures) for the shared selection criteria. If the selection is unclear, check the original and the knowledge graph first.

<a id="본문표그림수식"></a>

## Text, tables, figures, and equations

- For documents with over 10,000 paragraphs, the parser reads XML directly. Compare the output with the original when the parser recovers damaged XML.
- Merging small chunks preserves the text order and joins distinct section headings with ` / `. Repeat the parse from script 03 to update headings in existing chunks.
- The equation index records displayable OMML and decoded OLE equations in document order. Linear text read from an equation image and entries registered in `equations.json` cover different material.
- Script 05 fills in LaTeX for flat OMML symbol sequences only. It preserves the original OMML and leaves LaTeX empty for structures such as fractions and scripts. The `mathml` field wraps OMML for storage and differs from converted content that a browser can render directly. OLE entries record the decoded linear text and leave `latex` and `mathml` empty.
- Check table HTML and the figure files and index alongside the text chunks. For composite figures, review `moreFilePaths` together with the original parts and XML.

See the [components guide](../../../../../common/process/internal_components.md#document-assets) for the differences between OMML, OLE, linear equations, and LaTeX, and for ways to check the original. Saving a figure file is separate from analyzing what the image shows.

## Meeting folders and output IDs

| Example input folder | Parsed meeting ID |
|----------------------|-------------------|
| `TSGR1_120` | `RAN1#120` |
| `TSGR1_84b` | `RAN1#84b` |
| `TSGR1_100_e` | `RAN1#100-e` |
| `TSGR1_101-e` | `RAN1#101-e` |
| `TSGR1_100b_e` | `RAN1#100b-e` |

Check the actual folder against the ID from script 03 and pass that output ID to scripts 04 through 07. See the [collection scope guide](../../../../build/standards/data_collection_scope.md) for general meeting naming rules.

## Rerun and check the outputs

`--resume` skips already processed documents. If the original or parser changes, start with script 03 for the selected number without `--resume`. Stop any active run before applying new code. Keep concurrent jobs from writing to the same output folder.

Find the outputs in `vectordb/parsed/tdocs/RAN1/<meetingId>/<tdocNumber>/`. Check the text, section headings, and token count, verify that the table and figure indexes point to files, and locate the equations in the original before [Step 2](step2_loading.md). Check metadata and the Qdrant write scope separately in the following steps.
