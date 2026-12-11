# RAN3 Phase 9: Vector index for TR sections

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-9/README.md)

This phase chunks TR sections and loads them into `ran3_tr_sections`. The Phase 5 `TechnicalReport` node joins through `trNumber`. The parser assigns its own section identifier, `trSectionId`.

## Inputs and entry points

| Step | Input | Script |
|---|---|---|
| Parse | `ontology/input/tsg/RAN/formal/TR/RAN3/` and `ontology/output/tsg/RAN/formal/parsed_tr/RAN3/tr_documents.json` | `tr-parser/01_parse_tr_chunks.py` |
| Load | `vectordb/parsed/tr/RAN3/{TR}/chunks.json` | `qdrant/01_load_qdrant.py` |
| Validate | `logs/tsg/RAN/formal/RAN3/phase-9/cq_test_dataset.json` | `validation/01_validate_search.py` |

Script paths are relative to `scripts/tsg/RAN/formal/RAN3/phase-9/`. This phase has no registered supplementary loader for individual releases.

## Verify the build

After parsing, review the selected inputs, exclusions, and chunks in each report's `chunks.json` and in `parse_summary.json`. After loading, cross-check collection IDs, text, releases and statuses, and the Phase 5 graph's `trNumber`. Use targeted reloading to replace content that has changed. `--resume` skips existing IDs even if their text has changed.

The default input directory supplies the TRs to parse. To search earlier editions as well, design and verify the collection scope, release-aware parsing, point identity, and query filters together. See the [update guide](../../../../../common/process/internal_update_guide.md).

Follow the [competency-question criteria](step3_validation.md) to validate search. Judge completion from the selected documents and the results on your own computer. Check metadata, graph links, and final answers separately.

## Related documentation

- [Overview](README.md)
- [Parsing](step1_tr_parsing.md)
- [Loading](step2_qdrant_loading.md)
- [Validation](step3_validation.md)
- [Design specification](design-spec/tdoc_vectordb_specs(TR).md)
