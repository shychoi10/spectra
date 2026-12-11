# RAN2 Phase 9 Step 3 — Validate TR search

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-9/step3_validation.md)

The question dataset tests retrieval from the latest layer in `ran2_tr_sections`. The input is `logs/tsg/RAN/formal/RAN2/phase-9/cq_test_dataset.json` and the results are saved as `cq_search_results.json` in the same directory. Check that questions, expected sections, and filters match your build scope.

## Assessment rules

| Mode | Pass condition or result |
|---|---|
| `prefix` | PASS when recall for exact or descendant matches at section boundaries is at least 0.5 |
| `exact_any` | PASS when at least one expected section is found |
| `filter_check` | PASS when the filter and results are present and every result matches the filter value |
| `noise_check` | `UNVERIFIED_LABELS` until the expected answers have been reviewed |
| `none` | `SKIP` for an item that does not need retrieval |

An empty expected-section list in `prefix` or `exact_any` yields `UNVERIFIED_LABELS`. Scores must be finite numbers. A question marked `defer` is excluded from execution and reported as `DEFER`, separately from items actually assessed.

The search uses `search_query`, filters, and `recall_at` and excludes historical points marked `releaseAware=true`. The report shows the top five section IDs, but scoring uses the search depth specified for the question. Recall measures the proportion of expected sections retrieved and is distinct from Precision@5.

## Run and interpret results

```bash
python3 -B scripts/tsg/RAN/formal/RAN2/phase-9/validation/01_validate_search.py --collection ran2_tr_sections
```

This command updates the prior output file. If there are no questions or initialization fails, it returns exit code 1. Exit code 0 requires at least one item in scope, with all such items graded PASS or explicitly marked SKIP. FAIL, unverified, and deferred items are reported separately from successful searches.

The search CQ measures retrieval and does not replace checks of generated answers or KG links. Compare the retrieved editions, sections, and source evidence with the question, and run the corresponding checks for KG and cross-database workflows. Keep expected answers and thresholds fixed when assessing an existing result.

- [Overview](README.md)
- [Parsing](step1_tr_parsing.md)
- [Loading](step2_qdrant_loading.md)
- [Design requirements](design-spec/tdoc_vectordb_specs(TR).md)
