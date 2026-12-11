# RAN4 Phase 6, Step 1 — Parse TDoc body text

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-6/step1_parsing.md)

Extract section-level body chunks and information about figures, tables, and equations from downloaded and converted TDocs. Start by validating one document. Compare the parse output with the original before expanding the scope.

## Parse and enrich just one TDoc

Follow the [shared procedure for re-extracting a single document](../../../../../common/process/internal_user_manual.md#single-tdoc-reextract). Set `TDOC_PARSER` to `scripts/tsg/RAN/formal/RAN4/phase-6/tdoc-parser` and use the actual `R4-…` TDoc number. Confirm that the original meeting directory matches the `RAN4#…` ID printed by Step 03. Then run Steps 03–07 sequentially for the same document.

Parsing and enrichment update local outputs. Check the [Step 2 loading guide](step2_loading.md) separately for the scope of changes to Qdrant.

## Input selection and identification

When a bundle has no direct DOCX or DOCM candidate, the parser searches subdirectories under the defined conditions. If a cover and a body are both present, it prefers the body. If the same document has both a distributed DOCX and a conversion, it selects one using the shared `docx_pick` rules. It normalizes TDoc numbers from folder names using the shared rules and keeps suffixes with a distinct meaning.

If several TDocs in the same meeting contain byte-identical files, the parser determines ownership from knowledge graph titles and evidence of the document’s identity. When it identifies the document assigned to that number, the parser records the selection in `documents.json`. Subsequent figure and equation steps open the same file. If the Neo4j connection used to confirm ownership fails, body parsing stops.

Metadata for attachments comes from the confirmed parent TDoc when necessary. The parser handles a placeholder with `_createdBy='phase-6-backfill'` separately from a document entirely absent from the graph. Check for missing documents, duplicates, and placeholders in the document inventory before proceeding.

## Figures, tables, equations, and chunks

Alongside the body chunks, the parser stores figure and table indexes and paths to original files. If figure part names collide, it uses full part paths to distinguish them. For additional files in composite figures and non-image originals, see the [shared TDoc body and figure contract](../../../../../reference/scripts/tsg/RAN/formal/common/README.md#tdoc-body-figures).

`equations.json` records provenance and linear text for OMML and OLE equations read from the body. Converting OMML to LaTeX and MathML differs from extracting linear text from OLE. OLE entries can have empty LaTeX and MathML fields, and an equation stored as an image needs a separate source check. See the [extraction policy](../../../../build/standards/extraction_policy.md) for the full procedure.

Separating the CR form from the Text Proposal and merging small chunks both affect the final `sectionTitle` and `content`. Check that the selected document keeps the intended section title and proposed changes. If you change the parser, let the current job finish, then rerun Step 03 followed by Steps 04–07, loading, and validation. `--resume` skips existing results, so leave it off for documents that need the changes.

## Outputs

```text
vectordb/parsed/tdocs/RAN4/{meetingId}/{tdocNumber}/
  chunks.json
  figures/index.json, figures/media/
  tables/index.json, tables/html/
  equations.json
```

See your run report for the actual document, chunk, figure, and equation counts. Next, [enrich the metadata and load Qdrant](step2_loading.md).
