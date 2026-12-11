# RAN1 Phase 9 Step 3 — Validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-9/step3_validation.md)

The input is `logs/tsg/RAN/formal/RAN1/phase-9/cq_test_dataset.json` and the output is `cq_search_results.json`. The current dataset has 43 CQs, with 39 for search and four for KG links. An older count of 26 active and 17 deferred does not describe current execution.

## Assessment rules

| Mode | CQs | Current implementation |
|---|---:|---|
| `prefix` | 31 | A hit matches an expected section ID or starts with it followed by `.` or `-`. Recall at least 0.5 is PASS. Empty expectations yield `UNVERIFIED_LABELS` |
| `filter_check` | 5 | PASS when both the filter and results exist and the returned field matches the filter value |
| `noise_check` | 3 | Below the CQ's max_score is PASS. At or above it is WARN. A max_score of 0 yields `UNVERIFIED_LABELS` |
| `none` | 4 | K-1 through K-4 are judged separately with Neo4j and Qdrant |

Search embeds `search_query`, applies the configured filters, and excludes `releaseAware=true` points. scenario_4 through scenario_6 also run as vector searches in this collection. Compare KG traversal, cross-collection queries, and natural-language answer quality independently against the design. Even CQs labeled for LLM questions currently measure whether the expected sections are retrieved.

Result scores must be finite numbers. A boolean, NaN, or infinity is invalid input.

## Stored retrieval results

| Record | Outcome |
|---|---|
| `logs/tsg/RAN/formal/RAN1/phase-9/cq_search_results.json` | 43 PASS |
| `logs/common/reembedding/local-space-migration/cq-revalidation/RAN1_p9.json` | 36 PASS, 4 FAIL, 3 WARN |

The table lists the recorded FAIL and WARN results from the local embedding space.

| CQ | Recorded local result |
|---|---|
| TR-CQ-3-1 | FAIL, top score 0.5694, recall 0.0 |
| TR-CQ-7-4 | FAIL, top score 0.679, recall 0.0 |
| TR-CQ-E-1 | WARN, top score 0.44, recall N/A |
| TR-CQ-E-2 | WARN, top score 0.5513, recall N/A |
| TR-CQ-E-3 | WARN, top score 0.5557, recall N/A |
| TR-CQ-LLM-1 | FAIL, top score 0.6713, recall 0.0 |
| TR-CQ-LLM-3 | FAIL, top score 0.6894, recall 0.0 |

## KG checks and scope

K-1 checks whether TR keys in Qdrant appear in the KG. K-4 checks that KG TRs other than version 0.0.0 have points. A stored complete key comparison found all 26 TRs from the files and Qdrant in the KG. Separate metadata checks cover release and status.

K-2 and K-3 use `LIMIT 10` without an order to select TRs. They compare release and status against the first Qdrant point and require at least 80% to pass. This sample does not replace the design's exhaustive 100% metadata accuracy requirement. K-1 and K-4 behavior on empty sets, duplicate KG nodes, and inclusion of historical points are also items to review.

## Exit status and assessment records

An empty CQ dataset or client initialization failure exits 1 and preserves the prior result. At least one active CQ with every active CQ at PASS is required for exit code 0. Other results return 1. The validator closes a Qdrant client it created on success, error, and interruption and preserves the first exception. Atomic output replacement preserves the prior report after failed or interrupted writes. Read the saved reports for each run's judgments and evidence.

`cq_ndcg_results.json` holds an earlier embedding space's LLM relevance evaluation, with mean nDCG@10 0.8366 and recall 0.0. These are not measurements of the current files or vector space. This review did not rerun the evaluator to verify the cause of the zero recall. Computing nDCG by reordering scores over the same search candidates evaluates ranking, not recall or generated-answer quality.

The [design requirements](design-spec/tdoc_vectordb_specs(TR).md) still set targets of 100% metadata and KG accuracy and separate natural-language answer criteria. Interpret the current assessments and K-2 and K-3 samples within the scope above. Check the full design criteria with separate measurements for the appropriate scope.

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-9/validation/01_validate_search.py --collection ran1_tr_sections
```

This command reruns search and replaces the result file.

## Related documents

- [Overview](README.md)
- [Parsing](step1_tr_parsing.md)
- [Loading](step2_qdrant_loading.md)
- [Design requirements](design-spec/tdoc_vectordb_specs(TR).md)
