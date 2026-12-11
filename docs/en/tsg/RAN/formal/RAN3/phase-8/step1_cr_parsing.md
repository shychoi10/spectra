# RAN3 Phase-8 Step-1: Parse CRs

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-8/step1_cr_parsing.md)

`cr-parser/01_parse_cr_chunks.py` reads CR DOCX files under `data/corpus/tsg/RAN/formal/change-requests/RAN3/derived/`. It distinguishes covers, pack attachments, and documents without CR forms. It prefers files recorded by Phase-4. If a selected CR lacks a converted file or cannot be opened, the parser reports failure and preserves the existing final output.

## Metadata and body text

The parser reads metadata from `cover_sheets.json` and `cr_documents.json` in `ontology/output/tsg/RAN/formal/parsed_cr/RAN3/`. Cover values take precedence for `title` and `work_item`. The entry in `cr_documents.json` takes precedence for `clauses_affected`. Phase-4 fills in missing titles and work items from original `.doc` files.

The parser reads paragraphs and tables after the CR form in document order. It recognizes text boundaries using keywords and table structure. Shared `docx_text` reads text boxes and equations. Deleted text uses `[DEL]…[/DEL]`.

| Element | Parsing rule |
|---|---|
| Tables and equations | Includes table-cell text, OMML equations, and readable OLE or MathType equation text |
| Ordinary images and complex diagrams | Keeps them distinct from body text. Check content and layout in the same source edition |
| Headings | Uses style ID names, outline levels, and inheritance to identify clauses |
| Change markers | Separates body text from markers for the start, end, and omission of changes |
| Tracked changes | Leaves out clauses without change markers, with exceptions for related clauses, direct formatting changes, leading body text, and similar cases |
| Converted XML and hidden text | Uses shared XML recovery and excludes hidden formatting history from body text |

Deletion markers include deleted symbols and structure inside equations. When linear text is insufficient to interpret two-dimensional layout or an image, see the [source inspection guide](../../../../../common/process/internal_user_manual.md#source-assets). An image placement marker and a figure caption serve different purposes.

## Chunk splitting

| Strategy | Approximate token rule | Result |
|---|---|---|
| A | Body under 100 | Includes the body in the header |
| B | Body under 2,000 | One header and one body chunk |
| C | Long body and at least two headings | Body chunks by clause |
| D | Other long bodies | Splits at about 2,000 tokens with about 200 tokens of overlap |

The final pass applies the 6,500-token cap with the actual encoder. It processes headers and bodies separately per CR and keeps each fragment's CR and specification prefix and final `Part i/N` marker. Merging small fragments uses separate estimates for clause splitting and actual encoder counts for hard-cap splitting. Neither rule sets a minimum size for every final chunk.

The parser reads `sectionIds` with `cr_clause.clause_candidates`, also used in Phase-4. Statistics record excluded unchanged clauses and how non-CR inputs were classified.

## Run and inspect outputs

```bash
python3 -B scripts/tsg/RAN/formal/RAN3/phase-8/cr-parser/01_parse_cr_chunks.py
```

The RAN3 parser runs sequentially. It writes `vectordb/parsed/cr/RAN3/ran3_cr_chunks.json` and `parse_stats.json`. It reports an error if no inputs or chunks are available or if a selected CR fails. After reviewing the outputs, proceed to [loading](step2_qdrant_loading.md). The files are replaced individually.

- [Phase guide](README.md)
- [Design specification](design-spec/tdoc_vectordb_specs(CR).md)
