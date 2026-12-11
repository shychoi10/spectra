# RAN2 Phase 6 Step 1 — Parse TDocs and extract source elements

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-6/step1_parsing.md)

Convert DOCX and DOCM text into searchable chunks and save reference assets for tables, figures, and equations. Compare the parse and enrichment results for one document against its original before expanding scope.

## Parse and enrich one TDoc

Follow the [shared single-document extraction procedure](../../../../../common/process/internal_user_manual.md#single-tdoc-reextract). Set `TDOC_PARSER` to `scripts/tsg/RAN/formal/RAN2/phase-6/tdoc-parser` and select the actual `R2-…` document number. Compare the original meeting directory with the `RAN2#…` ID emitted by script 03, then process that same document through scripts 03–07 in order.

Parsing and enrichment update local outputs. Confirm what to write to Qdrant separately in the [Step 2 loading guide](step2_loading.md).

## Inputs and document choice

The input is `data/corpus/tsg/RAN/formal/meetings/RAN2/derived/<meeting>/Docs/<TDoc number>/`. Compare the actual document number with Phase 1 KG data before parsing.

| Case | Handling |
|---|---|
| Document inside a nested directory | Search inside nested directories when no direct candidate exists and only ZIPs or auxiliary files are present. |
| Cover sheet and specification draft bundled together | Compare the cover filename, body candidate, and specification number in Title. Read the cover if it is the only candidate. |
| DOC and DOCX copies of the same document | Compare body character counts in the converted and original distributed copies. Prefer the distributed DOCX if counts match. Keep the original files. |
| Identical document under different numbers at one meeting | Compare titles and numbers with the shared document ownership rules. If a replacement file is selected, record it in `documents.json` so enrichment uses that same file. |
| Other-WG number or attachment suffix | Record why a number issued by another WG was excluded. Preserve valid attachments under distinct identifiers. |

For details, see the [TDoc text and figure processing contract](../../../../../reference/scripts/tsg/RAN/formal/common/README.md#tdoc-body-figures). Check originals and KG metadata before proceeding when selection is unclear.

## Text, tables, figures, and equations

- Document files with more than 10,000 paragraphs use direct XML parsing. Compare recovered body text against the original when repairing damaged XML.
- Merging small chunks preserves text order and keeps distinct section titles separated by ` / `. To refresh existing chunk titles, parse again from script 03.
- The equation list records displayable OMML and recognized OLE equations in document order. Linear text recovered from equation images has a different scope from equations registered in `equations.json`.
- Inspect table HTML and figure files and indexes alongside the text chunks. For compound figures, check `moreFilePaths` along with the original parts and XML.

The [component guide](../../../../../common/process/internal_components.md#document-assets) explains the differences among OMML, OLE, linear notation, and LaTeX and how to verify them in the original. Preserving an image file is distinct from analyzing its contents.

## Meeting directories and output IDs

| Example input directory | Parsed meeting ID |
|---|---|
| `TSGR2_130` | `RAN2#130` |
| `TSGR2_93bis` | `RAN2#93bis` |
| `TSGR2_109_e` | `RAN2#109-e` |
| `TSGR2_110-e` | `RAN2#110-e` |
| `TSGR2_109bis-e` | `RAN2#109bis-e` |

Compare the actual directory with the ID from script 03 and pass that output to scripts 04–07. See the [collection scope guide](../../../../build/standards/data_collection_scope.md) for meeting naming rules.

## Rerun and check results

`--resume` skips previously processed documents. If the original or parser changed, select that TDoc and run from script 03 without `--resume`. Stop active runs before applying new code. Use one writer per output directory.

Outputs are under `vectordb/parsed/tdocs/RAN2/<meetingId>/<tdocNumber>/`. Check text, section titles, token counts, files named by the table and figure indexes, and original equation locations. Then continue to [Step 2](step2_loading.md) and confirm the metadata and Qdrant update scopes separately.
