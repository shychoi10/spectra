# RAN3 Phase 6: TDoc full-text search

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-6/README.md)

This phase parses RAN3 contributions (TDocs) into `ran3_tdoc_chunks`. Use semantic search for contributions about radio access network architecture or interfaces such as F1, Xn, and NG. Filter results by organization, meeting, release, and agenda using the Phase 1 knowledge graph (KG). Each PC builds its own selected scope.

## Steps and inputs

| Step | Work | Guide |
|---|---|---|
| Step 1 | Parse DOCX and DOCM, extract tables, figures, and equations, and create chunks | [Parsing](step1_parsing.md) |
| Step 2 | Add KG metadata, embed locally, and load into Qdrant | [Loading](step2_loading.md) |
| Step 3 | Validate originals, parsed text, search, filters, and graph joins | [Validation](step3_validation.md) |

Inputs are under `data/corpus/tsg/RAN/formal/meetings/RAN3/derived/<meeting>/Docs/<TDoc number>/`. Convert DOC files in Phase 0 and load the TDoc into the Phase 1 KG first. If title and source are both empty or graph joins are incomplete, inspect parser errors and the preceding load. See the [shared contract](../../../../../reference/scripts/tsg/RAN/formal/common/README.md#tdoc-body-figures) for explicitly registered supplemental nodes and attachment IDs.

Use scripts and databases for the selected working group (WG). Parsing, metadata enrichment, and KG validation share endpoint checks, which refuse overrides pointing to another WG's registered port. Verify that any custom endpoint also serves your intended WG.

## Start with one document

Follow the resource and smoke checks in the [installation guide](../../../../../common/process/internal_install_guide.md). Select one real document as in [Step 1](step1_parsing.md#parse-and-enrich-one-tdoc). `--tdoc` chooses its number and `--meetings` selects the source meeting folder. Use the meeting ID emitted by script 03 for `--meeting` in later enrichment.

Run scripts 03–07 before Step 2. Check the parser selection and loader scope separately. Start in the smoke run's working copy and verify the collection name. `--recreate` replaces a collection, so confirm the target and backup first.

## RAN3 documents

Compare converted DOC content and XML recovery results against the original. Extension matching is case-insensitive.

Shared rules cover cover sheets with main text, nested archive folders, DOC and DOCX copies, and duplicates from the same meeting. Record exclusions for TDoc numbers issued by other WGs and keep attachment suffixes as distinct IDs. Verify the folder-to-ID mapping before expanding the scope.

Start with one worker and check memory before adding concurrency. If a document is slow, inspect its size, format, and parser errors. Keep simultaneous jobs from writing to the same output directory.

## Outputs and completion

Outputs live under `vectordb/parsed/tdocs/RAN3/<meetingId>/<tdocNumber>/`. Compare `chunks.json`, `figures/index.json`, `tables/index.json`, and `equations.json` with the original. See [components](../../../../../common/process/internal_components.md#document-assets) for table HTML, figure files and original document parts, OMML and OLE, and LaTeX.

Integrity, search competency questions (CQs), metadata filters, and KG consistency check different properties. Judge completion from results for your input, editions, and model. Empty checks and `UNVERIFIED` do not establish completion. Historical database counts and search scores in design notes are separate from expectations for your PC.

TDoc document types differ from TS body classifications such as `RRCParameter`, `CapabilityItem`, `Procedure`, `PerformanceRequirement`, and `ConformanceTest`. Use the [review-input guide](../../../../../reference/ontology/config/README.md) to gather evidence for new Feature definitions or relations.

## Related documentation

- [Design rationale and historical observations](design-spec/tdoc_vectordb_specs(Tdoc).md)
- [Add a new meeting](../phase-10/README.md)
- [Inspect original document assets](../../../../../common/process/internal_user_manual.md#source-assets)
- [Updates and re-embedding](../../../../../common/process/internal_update_guide.md)
