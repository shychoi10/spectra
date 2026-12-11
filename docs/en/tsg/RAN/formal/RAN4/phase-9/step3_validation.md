# RAN4 Phase 9, Step 3: Search validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-9/step3_validation.md)

`validation/01_validate_search.py` compares the selected TR collection with the expected results in `logs/tsg/RAN/formal/RAN4/phase-9/cq_test_dataset.json`. Check the sources behind the labels and their review status first. Results go to `cq_search_results.json` in the same directory.

## Current pass criteria

| Condition | Result |
|---|---|
| `filter_check` | PASS if the filter and results are nonempty and every payload meets the filter. |
| `noise` | Compare the highest score with `max_score` if specified. Otherwise, report `UNVERIFIED_LABELS`. |
| `none` | SKIP. |
| `prefix` | PASS at a boundary-aware clause hit rate of at least 0.5. |
| `exact_any` | PASS if at least one expected clause appears. |
| Empty expected clauses | `UNVERIFIED_LABELS`. |
| Unsupported mode | `UNKNOWN`. |

Scores must be finite numbers. A `noise` result above the threshold is WARN and does not count as a pass. Excluding SKIP and DEFER, there must be at least one evaluated item and all must pass for exit code 0.

The default search excludes points where `releaseAware=true`. Use `specReleases` to query a specific release. Distinguish the top results shown from the full number of results used for scoring.

```bash
python3 -B scripts/tsg/RAN/formal/RAN4/phase-9/validation/01_validate_search.py
```

Preserve the previous results before running the validator. For failures and pending results, compare input versions, text, filters, and expected clauses. Keep labels independent from observed results. Check the sources and citations for generated answers in a separate task run. See the [design specification](design-spec/tdoc_vectordb_specs(TR).md) for rationale.
