# RAN2 Phase 8 Step 1 — Parse CRs

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-8/step1_cr_parsing.md)

`scripts/tsg/RAN/formal/RAN2/phase-8/cr-parser/01_parse_cr_chunks.py` reads CR DOCX files from `data/corpus/tsg/RAN/formal/change-requests/RAN2/derived/` and creates searchable chunks from the rationale, change summary, and revised text.

## Inputs and metadata

The shared `cr_inputs.without_covers` excludes cover sheets, and inputs are deduplicated by TDoc number. Prefer the file recorded by Phase 4 when one is available. Metadata comes from `ontology/output/tsg/RAN/formal/parsed_cr/RAN2/cover_sheets.json` and `cr_documents.json`.

For `title` and `work_item`, the cover-sheet value takes precedence, with the CR record as a fallback. For `clauses_affected`, the CR record takes precedence. Phase 4, not this parser, reads the original `.doc` again to recover Title or Work item.

Processing statistics distinguish CR text from cover sheets, attachments, and documents without a CR form. For unconverted or unrecognized inputs, check the original and the Phase 4 record before continuing.

## Text, tables, and equations

The parser reads Word XML paragraphs and tables after the CR form table in document order. Keywords and table structure define where the form ends. It reads table contents as text, so compare the original table when merged cells, headings, or units are needed to interpret the data.

The shared `docx_text` handles text boxes, equations, and deletions.

- OMML equation text preserves symbols, indices, fractions, and other structures in linear form.
- Equation Editor and MathType OLE equations use text from the `Equation Native` stream or preview. MathType signatures help identify equation images in WMF and EMF. A figure combining multiple shapes and text is not treated as a single equation.
- Deleted text and deleted equation spans use `[DEL]…[/DEL]`. The parser preserves deletion state when splitting and repairs markers at chunk boundaries.

This processing is distinct from recovering the original two-dimensional layout or interpreting ordinary images. The parser does not insert a location marker for every ordinary figure. When using a figure, table, or equation as evidence in an answer, follow the [source element check](../../../../../common/process/internal_user_manual.md#source-assets) to verify the same document and edition.

Heading detection uses style names, outline levels, and inheritance rather than treating digits in styleId as heading levels. Hidden formatting history is excluded from the text. When corrupt XML is repaired before parsing, check that the repair preserves its text.

## Changed sections and chunk boundaries

For CRs with tracked changes, omit sections without change markers before selecting a chunking strategy. Preserve CRs without tracked changes, sections listed in Clauses affected and their ancestors and descendants, sections with direct underline or strikethrough, and text before the first heading. `parse_stats.json` records the omitted sections under `unchangedSectionsOmitted`.

| Strategy | Condition | Chunks |
|---|---|---|
| A | Body below 100 tokens | Include the body in the header |
| B | Body below 2,000 tokens | Header plus one body chunk |
| C | Long body with at least two headings | One body chunk per section |
| D | Other long bodies | Target 2,000 tokens and 200 tokens of overlap |

Strategy selection and initial splitting estimate token counts from character counts. Before writing, the actual tokenizer enforces a 6,500-token cap and records `tokenCount`. Each part has the CR and specification information restored. `Part i/N` and the chunk index reflect the final split.

Short parts are merged with neighbors only after confirming they occupy contiguous source spans. When a merge exceeds the cap or the source location cannot be confirmed, short parts may remain. Fifty tokens is therefore not a minimum for every output. The parser distinguishes notices marking the start, end, or omission of a change from the change itself and excludes those notices.

Chunk IDs use the TDoc number, chunk type, and position. `sectionIds` records sections from Clauses affected through `cr_clause.clause_candidates` as `{spec}-{section}`. ASN.1 definition names are not included in the list of section numbers.

## Run and handle failures

```bash
python3 -B scripts/tsg/RAN/formal/RAN2/phase-8/cr-parser/01_parse_cr_chunks.py --workers 4
```

`--workers N` defaults to 8. Check available PC memory and reduce the number for the workload, or run in order through `--sequential`. The large Phase 4 metadata dictionaries are transferred once during worker initialization. If the worker pool exits unexpectedly, only unfinished documents are retried with fewer workers. Failure with one worker returns exit code 1.

`--resume` skips TDocs whose headers already exist. After editing an original under the same TDoc number, verify that the change was loaded instead of assuming resume refreshed it.

The parser publishes a successful result only when there are inputs and chunks and no parsing errors remain. It replaces each file after writing a temporary file. Replacing the chunk and statistics files is not a single transaction, so check the exit status and contents of both.

| Output | Path |
|---|---|
| Chunks | `vectordb/parsed/cr/RAN2/ran2_cr_chunks.json` |
| Statistics | `vectordb/parsed/cr/RAN2/parse_stats.json` |

Next, [load](step2_qdrant_loading.md) and [validate](step3_validation.md). The [design specification](design-spec/tdoc_vectordb_specs(CR).md) provides detailed requirements.
