# RAN2 Phase 7 Step 3 — Validate TS search

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-7/step3_validation.md)

Check whether TS chunks in the selected scope retrieve relevant sections. The validator searches the latest layer of `ran2_ts_sections` and excludes earlier points marked `releaseAware=true`. If your work calls for a particular release, also verify a search that explicitly selects that release.

## Input and command

The question dataset is `logs/tsg/RAN/formal/RAN2/phase-7/cq_test_dataset.json`. Check that the specifications, sections, and answer evidence match your build. Keep the expected answers fixed when assessing the results.

```bash
python3 -B scripts/tsg/RAN/formal/RAN2/phase-7/validation/01_validate_search.py
```

The command saves `cq_search_results.json` in the same directory. Save a copy first if you need the previous results. Each assessment uses that question's `recall_at`, and the detail includes the top five search results.

## Assessment modes

| Mode | Pass condition or result |
|---|---|
| `filter_check` | PASS when results exist and every result matches the specified filter value |
| `exact_any` | PASS when at least one expected section ID is found |
| `prefix` | PASS when recall for exact or descendant matches at section boundaries is at least 0.5 |
| `none` | PASS when the highest score is below the question's `max_score` |
| `noise_check` | `UNVERIFIED_LABELS`, pending manual review |
| Other modes | `UNKNOWN` |

An empty expected-section list in `exact_any` or `prefix` yields `UNVERIFIED_LABELS`. Exit code 0 requires all questions to pass. An empty list, connection failure, FAIL, or unverified result does not count as a pass.

## Interpret results and check KG links

Search CQs compare retrieval to stored answers and filters. A dataset category named "answer quality" does not make this an assessment of generated-answer accuracy. Check the number of questions and statuses, plus the documents, sections, and editions returned.

Phase 3 IDs include releases, while Phase 7 section IDs may not. Check KG connections by specification number, section number, and edition with the separate KG consistency check rather than comparing ID sets directly.

- [Overview](README.md)
- [Parsing](step1_ts_parsing.md)
- [Loading](step2_qdrant_loading.md)
- [Design](design-spec/tdoc_vectordb_specs(TS).md)
