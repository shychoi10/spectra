# RAN5 Phase 8, Step 1 — Parse CR body text

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-8/step1_cr_parsing.md)

The parser uses WG metadata from `cr_documents.json` and `crpacks.json`. It prefers the title on the CR form and uses the Phase 4 title as a fallback. It gets the work item from Phase 4 and leaves missing meeting or submission-target fields blank. The parser first checks the CR inputs referenced by metadata and their DOCX conversions. If a required DOC file has not been converted, it refuses the input rather than reporting success with empty output. It classifies covers and identified auxiliary attachments by their roles.

## Extracting content

The header includes the reason, summary, consequences, affected clauses, category, and title from the CR form. The body contains the proposed changes. The parser handles tracked deletions and hidden text according to the document’s display rules. It preserves the location and provenance of OMML and OLE equations, tables, and figures. See the [extraction policy](../../../../build/standards/extraction_policy.md) for details and instructions for reopening the original document.

## Forms and section bodies

The body starts after the last relevant form table. When it is inside the table, the parser follows the `body_in_cells` path. The fallback that uses headings and divider lines applies only when the form is missing. Registered supplemental inputs must pass provenance, hash, and CR identifier checks.

When splitting by section, the parser associates a heading without content with the following body text. Even a short `body_section` keeps its own `chunkSectionId` so identifiers remain distinct across sections.

## Chunking strategies

| Strategy | Conditions and handling |
|---|---|
| A | Combine the header and body when the body is under 100 tokens and the header contains at least 20 |
| B | Otherwise, use a single body chunk if the body is under 2,000 tokens |
| C | For a long body with at least two sections, split at section boundaries |
| D | Split other long bodies into 1,500-token chunks with an overlap of 80 tokens |

After splitting the body, the parser checks the shared `HARD_MAX` limit of 6,500 tokens. The 50-token minimum applies to short fragments created by splitting and does not set a minimum length for every original section. `totalChunks` includes the header.

The parser stores chunks at `vectordb/parsed/cr/RAN5/ran5_cr_chunks.json` and statistics at `logs/tsg/RAN/formal/RAN5/phase-8/parse_stats.json`. Each file is saved atomically, so after a failure, check the run scope recorded for both the chunk file and the statistics.

The next step is [loading into Qdrant](step2_qdrant_loading.md).
