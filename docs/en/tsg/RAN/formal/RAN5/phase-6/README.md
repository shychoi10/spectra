# RAN5 Phase 6 — Search TDoc body text

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-6/README.md)

This phase parses the body of RAN5 meeting contributions (TDocs) and loads them into `ran5_tdoc_chunks`. Use semantic search to find contributions about device conformance testing and test procedures, then narrow results with company, meeting, release, and agenda data from the Phase 1 knowledge graph. Each PC builds the corpus and databases for its selected scope.

## Stages and inputs

| Stage | What it does | Guide |
|---|---|---|
| Step 1 | Parse DOCX and DOCM bodies, extract tables, figures, and equations, and split the text into chunks | [Parsing](step1_parsing.md) |
| Step 2 | Enrich metadata from the graph, create local embeddings, and load Qdrant | [Loading](step2_loading.md) |
| Step 3 | Check source documents, body text, search results, filters, and graph links | [Validation](step3_validation.md) |

The input directory is `data/corpus/tsg/RAN/formal/meetings/RAN5/derived/<meeting>/Docs/<TDoc number>/`. Convert DOC originals to DOCX in Phase 0 and finish loading the selected TDoc into the Phase 1 graph first. If both the title and submitting organization are missing, or graph links are missing, check for parsing errors and review the earlier load. The [shared contract](../../../../../reference/scripts/tsg/RAN/formal/common/README.md#tdoc-body-figures) defines how to handle explicitly registered supplemental graph nodes and attachment identifiers.

Use the script paths and databases for the selected WG. The parser, metadata enrichment, and graph validation share an endpoint check. That check rejects environment variables that point to ports registered to a different WG before making a connection. If you use a custom address, verify that it points to the actual database for the WG.

## Start with one document

Run the small-scale verification and resource checks in the [installation guide](../../../../../common/process/internal_install_guide.md). Process one real document using [Step 1’s targeted run](step1_parsing.md#parse-and-enrich-just-one-tdoc). Use `--tdoc` for its document number and `--meetings` for the original meeting directory. For the enrichment stages, pass the meeting ID printed by Step 03 to `--meeting`.

Proceed to Step 2 after parsing and enrichment in Steps 03–07. Check the parser’s selection separately from the loader’s scope. Start with the working source tree for the small-scale verification and verify the target collection. Use `--recreate` only when you have identified the collection to replace and have a backup.

## Working with RAN5 documents

The parser converts location suffixes and doubled underscores in meeting directory names into meeting IDs. For instance, it maps `TSGR5_86_Electronic` to `RAN5#86-e` and `TSGR5__101_Chicago` to `RAN5#101`.

The shared file selection rules cover bundles with both covers and drafts, nested ZIP directories, DOC and DOCX copies, and duplicate documents within one meeting. The parser records why it excludes a TDoc number issued by another WG, and preserves an identifier with an attachment suffix separately. Compare actual directories with parsed IDs before expanding the meeting scope.

Start with one worker and check memory before increasing the count. If a document takes a long time to parse, first check its size, format, and errors. Avoid running jobs concurrently against the same output directory.

## Applying reviewed supplemental documents

Prepare the supplemental list locally by checking cover sheets, meeting report entries, and the original file’s SHA. Save it at `ontology/input/tsg/RAN/formal/meetings/RAN5/tdoc_source_supplements.json`. The list and source files are local build inputs. The Step 03 parser reads verified supplemental Word documents for the selected meetings as well.

`tdoc_supplement_vectors.py --wg RAN5` compares the supplemental documents with existing results. With `--apply`, it applies changes using the production parser and the registered local encoder, then reads back the payload and vectors for verification. Use `--native-only` to select verified PPTX and XLSX inputs and XLS files with a recorded mapping between original and converted files. The process preserves slide, sheet, and cell coordinates in the text. Regular Word parsing and CR loading keep their separate scopes. Before running, check the review evidence in the list and the TDoc scope for the change. See [§2.6 of the design specification](design-spec/tdoc_vectordb_specs(Tdoc).md) for input requirements.

## Outputs and completion criteria

Outputs are under `vectordb/parsed/tdocs/RAN5/<meetingId>/<tdocNumber>/`. Compare `chunks.json`, `figures/index.json`, `tables/index.json`, and `equations.json` with the relevant original document. See the [component guide](../../../../../common/process/internal_components.md#document-assets) for HTML tables, figures and original parts, OMML and OLE equations, and the scope of LaTeX representations.

Integrity, search CQs, metadata filters, and graph consistency check different conditions. Use checks and run records that match your inputs, versions, and model to determine completion. An empty check set or an `UNVERIFIED` verdict does not demonstrate completion. Treat historical database counts and search scores saved in the design specification as observations, not targets for your own PC.

TDoc chunk document types are separate from `RRCParameter`, `CapabilityItem`, `Procedure`, `PerformanceRequirement`, and `ConformanceTest`, which classify TS text. To add Feature definitions and relationships, prepare source evidence as described in the [review input guide](../../../../../reference/ontology/config/README.md).

## Related documentation

- [Design background and historical observations](design-spec/tdoc_vectordb_specs(Tdoc).md)
- [Adding a new meeting](../phase-10/README.md)
- [Checking elements in the original document](../../../../../common/process/internal_user_manual.md#source-assets)
- [Update and re-embedding guide](../../../../../common/process/internal_update_guide.md)
