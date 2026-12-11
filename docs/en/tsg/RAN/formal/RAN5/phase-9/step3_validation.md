# RAN5 Phase 9, Step 3: Search validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-9/step3_validation.md)

`validation/01_validate_search.py` compares the selected TR collection with the expected results in `logs/tsg/RAN/formal/RAN5/phase-9/cq_test_dataset.json`. Check the sources behind the labels and their review status first. Results go to `cq_search_results.json` in the same directory.

## Current pass criteria

Compare each CQ's `expected_section_ids` exactly against the returned clause IDs. Among results that meet `min_score`, the hit rate must be at least 0.5 and the number found must meet `expected_min_rows` for a PASS. Some matches below these requirements give PARTIAL, and zero matches give FAIL. An empty expected set gives `UNVERIFIED_LABELS`.

Apply the cosine minimum to the unrounded `bi_score`. The check fails if a reranked result has no `bi_score` or if its score or threshold is not a finite number. Do not compare `rerank_score` with the cosine minimum. The result file records the minimum applied and the number of qualifying results.

Parsing checks require the expected fields and token information. Graph check K-01 queries the presence of input TRs. K-02 queries `IMPACTS_SPEC` links for `source_verified` TRImpact assertions. K-02 lists TRs with these links. It does not establish a causal relationship for every input TR.

Exit code 0 requires parsing status OK, all CQs passing, and all executed graph checks passing. Record `--skip-kg` as a run without graph checks. An empty CQ set, failure to initialize search, or a graph query error does not qualify as a full pass.

This validator searches the latest layer and excludes points where `releaseAware=true`. The `specReleases` filter operates within that same scope. Validation covering historical release points is separate. For `filter` in a CQ, specify one field condition. Distinguish the top results shown from the full number used for scoring.

```bash
python3 -B scripts/tsg/RAN/formal/RAN5/phase-9/validation/01_validate_search.py
```

Preserve the previous results before running the validator. For failures and pending results, compare input versions, text, filters, and expected clauses. Keep labels independent from observed results. Check the sources and citations for generated answers in a separate task run. See the [design specification](design-spec/tdoc_vectordb_specs(TR).md) for rationale.
