# RAN1 Phase 9 — TR section Vector DB

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-9/README.md)

This phase creates section-level chunks from TRs and loads them into `ran1_tr_sections`. `trNumber` links to `TechnicalReport` from Phase 5. `trSectionId` identifies the TR section in the chunks. Search CQs and natural-language answer quality require separate validation.

## Inputs and execution paths

| Step | Input | Script |
|---|---|---|
| Step 1 | `ontology/input/tsg/RAN/formal/TR/RAN1/` and Phase 5 `tr_metadata.json` | `tr-parser/01_parse_tr_chunks.py` |
| Step 2 | `vectordb/parsed/tr/RAN1/{TR}/chunks.json` | `qdrant/01_load_qdrant.py` |
| Step 3 | `logs/tsg/RAN/formal/RAN1/phase-9/cq_test_dataset.json` | `validation/01_validate_search.py` |
| Group releases | `data/corpus/tsg/RAN/formal/TR/RAN1/source/{TR}/Rel-*/` and latest inputs | `tr-parser/02_parse_release_chunks.py` |
| Load releases | `vectordb/parsed/tr/RAN1/release-aware/release_groups.json` | `qdrant/02_load_release_points.py` |

The scripts are under `scripts/tsg/RAN/formal/RAN1/phase-9/`. See each step for the parsing and loading procedures.

## Measured file inputs and collection

The figures below are from saved measurements of the inputs and collection. The run read all chunk files and Qdrant payloads without vectors and used a read transaction for Neo4j. It aggregated existing CQ results. Compare the input and result from each run together. The latest layer excludes points marked `releaseAware=true`.

| Measure | Count |
|---|---:|
| TRs with chunk files | 26 |
| File chunks / unique sections | 3,323 / 2,726 |
| Duplicate chunk IDs / empty text | 0 / 0 |
| Qdrant total / latest / earlier releases | 3,242 / 3,143 / 99 |
| Shared IDs across files and latest layer | 3,081 |
| IDs only in files / only in latest layer | 242 / 62 |
| Shared IDs whose text differs | 1,317 |
| TR keys missing from KG among file TRs / Qdrant TRs | 0 / 0 |

The measured `parse_summary.json` records 26 TRs, 3,538 sections, 812 exclusions, 2,726 chunkable sections, 21 giant sections, and 3,323 final chunks. The final total matches the complete file count. The 38.742 file is an object with `stats` and contains 58 chunks. The observed Qdrant collection contains 49 points for that TR. Compare file and loading state per run.

Stored `tokenCount` ranged from 2 to 6,467, with 230 chunks under 50 tokens. The current giant-section branch estimates tokens as character count divided by 4, then `enforce_hard_max` counts with the encoder tokenizer to set the final value. This measurement aggregates stored token counts and does not check vector input truncation separately.

## Release plan and loading records

At the time of measurement, `release_groups.json` contained 493 groups matching latest text, 94 groups with different text, and 139 chunks to embed. Use the 36 `parse_failures` alongside the per-input results for that plan.

The stored load report records an increase from 3,143 to 3,242 points, 99 new points, and four checks passed. The measured historical layer also had 99 points, but the compared plan contained 40 additional IDs, and text differed for 62 of the 99 shared IDs. Interpret PASS within the scope of the reported run. Check parity with the 139-point plan separately.

The default payload update excludes `releaseAware=true`. `--resume` skips any point whose chunk ID is already present, so compare text and payload changes independently. `--recreate` on the main loader includes historical points in the replacement scope. When the main loader rewrites a point, any fields added by the release loader are replaced by the new payload. The loader confirms selected chunks contain text before creating a model or client, and closes clients it owns on success, error, or interruption.

## Stored CQ results

| Record | Outcome | Location |
|---|---|---|
| Earlier embedding space | 43 PASS | `logs/tsg/RAN/formal/RAN1/phase-9/cq_search_results.json` |
| Revalidation in local embedding space | 36 PASS, 4 FAIL, 3 WARN | `logs/common/reembedding/local-space-migration/cq-revalidation/RAN1_p9.json` |

The saved dataset has 43 CQs. The current prefix check uses section boundaries and returns `UNVERIFIED_LABELS` when expected values are empty. A filter check passes when both the filter and results exist and all returned values match. Exit code 0 requires at least one active CQ and all active CQs at PASS. The KG release and status check samples one point from each of up to 10 TRs. See [Step 3](step3_validation.md) for the results and scope. The stored results above are separate from a new search over the 3,323 file chunks.

## Compare design and implementation

Appendix A and the success criteria in the [design requirements](design-spec/tdoc_vectordb_specs(TR).md) still apply. P9-V03 and V08 refer to 2,967, while the measured files above contain 3,323. Keep the counts tied to their respective inputs and runs. Use original files and regression tests to check References subsections and how the parser classifies sections consisting only of tables as void. Verify exhaustive KG requirements separately from the sampling described above.

## Related documents

- [Parsing](step1_tr_parsing.md)
- [Loading](step2_qdrant_loading.md)
- [Validation](step3_validation.md)
- [Design requirements](design-spec/tdoc_vectordb_specs(TR).md)
