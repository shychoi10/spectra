# Step-3: Validate TS retrieval

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-7/step3_validation.md)

The validator queries `ran3_ts_sections` using `logs/tsg/RAN/formal/RAN3/phase-7/cq_test_dataset.json`. By default it excludes `releaseAware=true` and searches current points. Prepare expected clauses for your specifications and releases before running.

## Decision rules

| `match_mode` | PASS criterion or outcome |
|---|---|
| `filter_check` | At least one result is returned and every returned value matches the requested value |
| `exact_any` | At least one expected clause ID is found |
| `prefix` | At least half the expected IDs match the same clause or a descendant separated by a `.` or `-` boundary |
| `none` | The highest score is below `max_score` |
| `noise_check` | Reports `UNVERIFIED_LABELS` for separate review |
| Unsupported value | `UNKNOWN` |

`exact_any` and `prefix` return `UNVERIFIED_LABELS` for empty expected-clause sets. An empty question set or client initialization failure fails the run. Exit code 0 requires all questions to pass. Deferred and unknown outcomes do not count as complete.

Judgments use each question's `recall_at` scope. Displayed summaries may show fewer items than the validator examined. This check measures retrieval against expected clauses. The answer pipeline checks final answer accuracy and source citations separately.

## Run and inspect results

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-7/validation/01_validate_search.py
```

The result goes to `logs/tsg/RAN/formal/RAN3/phase-7/cq_search_results.json`. A new run replaces this file, so copy existing results before a run if you need to compare them. If the save fails, the previous result file is preserved.

The KG link check matches specification number, clause number, and release together instead of comparing Phase-7 `sectionId` and the Phase-3 release-specific identifier as strings. Read source fidelity, KG links, and retrieval relevance as separate check results.

- [Phase guide](README.md)
- [Design](design-spec/tdoc_vectordb_specs(TS).md)
