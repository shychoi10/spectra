# RAN4 Phase 8, Step 1 — Parse CR body text

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-8/step1_cr_parsing.md)

The parser combines `cover_sheets.json` and `cr_documents.json`. It prefers the title and work item from the form and the affected clauses from document metadata. The parser first checks the CR inputs referenced by metadata and their DOCX conversions. If a required DOC file has not been converted, it refuses the input rather than reporting success with empty output. It classifies covers and identified auxiliary attachments by their roles.

## Extracting content

The header includes the reason, summary, consequences, affected clauses, category, and title from the CR form. The body contains the proposed changes. The parser handles tracked deletions and hidden text according to the document’s display rules. It preserves the location and provenance of OMML and OLE equations, tables, and figures. See the [extraction policy](../../../../build/standards/extraction_policy.md) for details and instructions for reopening the original document.

## CRs with more than one body file

`cr_attachments.continuations` uses a companion file as continuation text if the directory has exactly one identified CR, the companion file has no form, and its section heading matches an affected clause missing from the main file. `parse_single_cr` merges the files in affected-clause order and records the continuation in the statistics. Unidentified companion files are not treated as CRs submitted directly to the TSG.

## Chunking strategies

| Strategy | Conditions and handling |
|---|---|
| A | Use a header-focused chunk when the body is under 100 tokens |
| B | Otherwise, use a single body chunk if the body is under 2,000 tokens |
| C | For a long body with at least two sections, split at section boundaries |
| D | Split other long bodies into 2,000-token chunks with an overlap of 200 tokens |

After splitting the body, the parser checks the shared `HARD_MAX` limit of 6,500 tokens. The 50-token minimum applies to short fragments created by splitting and does not set a minimum length for every original section. `totalChunks` includes the header.

The parser stores chunks at `vectordb/parsed/cr/RAN4/ran4_cr_chunks.json` and statistics at `vectordb/parsed/cr/RAN4/parse_stats.json`. Each file is saved atomically, so after a failure, check the run scope recorded for both the chunk file and the statistics.

The next step is [loading into Qdrant](step2_qdrant_loading.md).
