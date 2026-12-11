# RAN3 Phase-8: Build the CR text vector database

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-8/README.md)

This phase loads change reasons and summaries as headers and the changed passages as body chunks in `ran3_cr_chunks`. It links Phase-4 CR metadata and Phase-7 TS clauses so you can trace a result to its document, specification, and affected clauses.

## Order and prerequisites

| Order | Script | Action | Details |
|---|---|---|---|
| 1 | `cr-parser/01_parse_cr_chunks.py` | Parse the CR body and generate chunks | [Parsing](step1_cr_parsing.md) |
| 2 | `qdrant/01_load_qdrant.py` | Embed locally and load Qdrant | [Loading](step2_qdrant_loading.md) |
| 3 | `validation/01_validate_search.py` | Check parsed artifacts, retrieval CQs, and KG links | [Validation](step3_validation.md) |

Scripts live under `scripts/tsg/RAN/formal/RAN3/phase-8/`. First collect the selected CRs, convert them to DOCX, and generate their Phase-4 metadata. The KG link checks also need the Phase-1 and Phase-4 graph for that scope and the Phase-7 TS collection.

Each machine builds its own sources, conversions, parsed outputs, and databases. For a first run, use the small verification in the [installation guide](../../../../../common/process/internal_install_guide.md) to check the environment and selected scope.

## Verify the result

- Check input and chunk counts, exclusions, and errors in `vectordb/parsed/cr/RAN3/ran3_cr_chunks.json` and `parse_stats.json`.
- Compare actual `tdocNumber`, `specNumber`, and `crNumber` values in the chunks with the source file. See the [source inspection guide](../../../../../common/process/internal_user_manual.md#source-assets) for tables, figures, and equations.
- Check success and failure counts in the load report and inspect the live collection. `--resume` skips existing IDs, so select changed text for a separate update.
- Read retrieval, parsing, and KG checks separately in `cq_search_results.json`. Also record which questions were deferred and the scope of runs that skipped search.

## Change retrieval criteria

A `criteria_gold` question builds its expected set from explicit conditions on CR metadata and header text, rather than a fixed list. When adding a question, define the query, filters, and expected-result criteria together and review them before looking at results. See [validation](step3_validation.md) for decision rules and completion criteria and the [shared contract](../../../../../reference/scripts/tsg/RAN/formal/common/README.md#cr-search-contract) for the roles of the search APIs.

- [Design specification](design-spec/tdoc_vectordb_specs(CR).md)
- [Scope changes and maintenance](../../../../../common/process/internal_update_guide.md)
