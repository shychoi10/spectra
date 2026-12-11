# RAN2 Phase 9 — TR section Vector DB

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-9/README.md)

This phase creates section-level chunks from TRs and loads them into `ran2_tr_sections`. `trNumber` links to `TechnicalReport` in Phase 5. `trSectionId` identifies the section in the parser output.

## Inputs and steps

| Step | Input | Script |
|---|---|---|
| [Parse the latest edition](step1_tr_parsing.md) | `ontology/input/tsg/RAN/formal/TR/RAN2/` and Phase 5's `tr_documents.json` | `tr-parser/01_parse_tr_chunks.py` |
| [Load the latest edition](step2_qdrant_loading.md) | `vectordb/parsed/tr/RAN2/{TR}/chunks.json` | `qdrant/01_load_qdrant.py` |
| [Validate search](step3_validation.md) | `logs/tsg/RAN/formal/RAN2/phase-9/cq_test_dataset.json` | `validation/01_validate_search.py` |
| Plan historical releases | `data/corpus/tsg/RAN/formal/TR/RAN2/source/{TR}/Rel-*/` and latest inputs | `tr-parser/02_parse_release_chunks.py` |
| Load historical releases | `vectordb/parsed/tr/RAN2/release-aware/release_groups.json` | `qdrant/02_load_release_points.py` |

The scripts are under `scripts/tsg/RAN/formal/RAN2/phase-9/`. Prepare the selected TR documents and Phase 5 metadata first. For earlier releases, collect the required editions, generate a release plan, then load its additional points.

## Check results and update

Look at each specification's inputs, section counts, and chunk counts in the latest chunk files and `parse_summary.json`. The release plan separates groups whose text matches the latest edition from groups needing a separate embedding. Confirm every required edition was read before treating the build as complete.

When comparing files with the database, check the latest layer separately from earlier points marked `releaseAware=true`. Compare text and edition information as well as IDs. `--resume` does not detect text changes under the same ID. If you replaced the collection through the latest-edition loader, rerun the historical release load too.

Review search CQ results for your build and data scope. Distinguish passes, failures, unverified items, and deferred items. Confirm the returned edition and sections match the question. For tables, figures, and equations, also follow the [source elements procedure](../../../../../common/process/internal_user_manual.md#source-assets).

- [Parsing](step1_tr_parsing.md)
- [Loading](step2_qdrant_loading.md)
- [Validation](step3_validation.md)
- [Design requirements](design-spec/tdoc_vectordb_specs(TR).md)
