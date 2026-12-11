# RAN3 Phase 9, Step 3: Validate TR retrieval

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-9/step3_validation.md)

Search `ran3_tr_sections` with questions in `logs/tsg/RAN/formal/RAN3/phase-9/cq_test_dataset.json`. Review the expected TR sections and `recall_at` against the scope you actually built.

## Criteria

| Mode | Criterion |
|---|---|
| `prefix` | PASS if recall is at least 0.5 for exact sections or descendants separated by a dot or hyphen |
| `exact_any` | PASS if at least one expected section ID is found |
| `filter_check` | PASS if both a filter and hits exist and all returned payloads match the filter |
| `noise_check` | Mark as `UNVERIFIED_LABELS` |
| `none` | Mark as SKIP because the question does not require search |
| Unsupported value | Mark as UNKNOWN |

`prefix` and `exact_any` with empty expected-section lists are marked `UNVERIFIED_LABELS`. Search scores must be finite. Missing questions or an unavailable client cause a failed exit.

The process exits with code 0 when at least one valid question remains after excluding DEFER and all counted questions pass. SKIP, deferred results, and unknown verdicts do not count as completed. The number of hits shown in the report is distinct from the `recall_at` window used for scoring.

## Run and interpret results

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-9/validation/01_validate_search.py --collection ran3_tr_sections
```

The validator writes `cq_search_results.json` in the same log directory. Keep inputs, document editions, query settings, and results together to compare runs.

If the requested hit count exceeds the number of filtered documents, the result can contain every document. Finding the expected sections in that case is distinct from validating ranking quality. Use the relevant checks in the [design specification](design-spec/tdoc_vectordb_specs(TR).md) for answer accuracy, quotations, and graph links.

- [Phase overview](README.md)
- [Parsing](step1_tr_parsing.md)
- [Loading](step2_qdrant_loading.md)
