# RAN2 Phase 8 — CR text Vector DB

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-8/README.md)

This phase splits CR rationale, summaries, and change text into chunks and loads them into `ran2_cr_chunks`. It stores document numbers and section IDs so you can look up Phase 4 CR and TDoc information alongside Phase 7 TS sections.

## Prerequisites and steps

Download the original CRs for the selected meetings and convert the Word files where needed. Prepare the Phase 4 CR metadata and cover-sheet information. If you also need to check links to TS sections, build the corresponding specifications in Phase 7. Prepare the originals, parsed outputs, and databases locally for the scope you chose.

| Step | Script | Check |
|---|---|---|
| [Parsing](step1_cr_parsing.md) | `cr-parser/01_parse_cr_chunks.py` | Input classification, text, tracked changes, equation handling, chunks, and statistics |
| [Loading](step2_qdrant_loading.md) | `qdrant/01_load_qdrant.py` | Local model, target collection, resuming, and handling changed text |
| [Validation](step3_validation.md) | `validation/01_validate_search.py` | Parsed structure, search CQ results, and KG and TS section links |

The scripts are under `scripts/tsg/RAN/formal/RAN2/phase-8/`. See the [CR Vector DB design specification](design-spec/tdoc_vectordb_specs(CR).md) for design requirements. The validation guide describes current CQ scoring and required inputs.

## Outputs and result checks

The parser writes `vectordb/parsed/cr/RAN2/ran2_cr_chunks.json` and `parse_stats.json` in the same directory. Use the current run to check chunk and TDoc totals, counts by type, errors, and reasons for exclusion. A file from an earlier run can still exist, so check the exit status and corresponding output together.

Validation writes `logs/tsg/RAN/formal/RAN2/phase-8/cq_search_results.json`. Review `searchResults`, `parsingValidation`, and `kgResults` separately. Retrieval judgments and document node checks answer different questions. As needed, compare the text with the original and check whether the returned sections and editions answer your question.

## Check source elements and refresh

Chunks contain text for search. For merged table cells, figure layouts, or two-dimensional equation structure, check the original of the same edition. See [parsing](step1_cr_parsing.md#text-tables-and-equations) for what the parser handles automatically and [source elements in the user manual](../../../../../common/process/internal_user_manual.md#source-assets) for how to verify them.

If you changed a chunk's text without changing its ID, `--resume` by itself does not refresh the chunk. Check how the loader treats existing IDs, reload the necessary scope, and verify it. To incorporate CRs from a new meeting, also follow Phase 11 in the [update guide](../../../../../common/process/internal_update_guide.md).
