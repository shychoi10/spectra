# RAN5 Phase 7, Step 3: Search validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-7/step3_validation.md)

`validation/01_validate_search.py` compares each competency query's search text, filters, and expected clauses with results from the selected TS collection. CQ datasets and results are kept under `logs/tsg/RAN/formal/RAN5/phase-7/`. For the first build, prepare the dataset for your scope and preserve any previous results before running the validator.

## Pass criteria

Scores must be finite numbers. The default search excludes points where `releaseAware=true`. An empty search result is distinct from a missing expected label.

| Condition | Result |
|---|---|
| `filter_check` | PASS if the filter and results are nonempty and every returned payload meets the filter. |
| `none` | PASS if the highest score is below the CQ's `max_score`. |
| `noise` | `UNVERIFIED_LABELS`. Review the expected labels first. |
| `prefix` | PASS if the hit rate is at least 0.5 when respecting `.` and `-` clause boundaries. |
| `exact_any` | PASS if at least one expected clause appears. |
| Empty expected clauses | `UNVERIFIED_LABELS`. |
| Unsupported mode | `UNKNOWN`. |

Check each CQ's status, retrieved clauses, and scores in the result file. Completion requires at least one evaluated CQ and a PASS for every evaluated CQ. `PARTIAL`, pending results, and unknown modes do not count as passes.

```bash
python3 -B scripts/tsg/RAN/formal/RAN5/phase-7/validation/01_validate_search.py
```

CQ search checks retrieval for predefined queries. For generated answers, check the source documents, relevant versions, and citations in a separate run for the task. See the [design specification](design-spec/tdoc_vectordb_specs(TS).md) for criteria and the [loading guide](step2_qdrant_loading.md) for the previous step.
