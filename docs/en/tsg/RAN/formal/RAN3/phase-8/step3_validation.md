# RAN3 Phase-8 Step-3: Validate retrieval, parsing, and KG links

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-8/step3_validation.md)

The validator checks parsed artifacts, retrieval CQs, and KG links separately. It reads `logs/tsg/RAN/formal/RAN3/phase-8/cq_test_dataset.json` and writes `cq_search_results.json` in the same directory. Use questions and expected-result rules that match your build scope.

## Retrieval decisions

For `criteria_gold` questions, shared `cr_cq_gold.py` applies specification, work item, clause, category, release, and keyword conditions to Phase-4 CR metadata and Qdrant headers. Vector similarity plays no part in building the expected set.

The population is the set of TDocs with a header that satisfy the CQ filters. An expected match on title qualifies as `strict`. An expected match on the title, cover change reason, or cover summary qualifies as `lenient`. The decision uses the number of `lenient` matches among the top 10 distinct TDocs.

| Mode | Decision |
|---|---|
| `criteria_precision_at_k` | PASS when hits reach `k_min` |
| `filter_conformance` | When all documents in the population are expected matches, PASS requires at least one result and all returned payloads matching the filter |
| `not_testable` | SKIP when the population or expected set is empty, or the current population offers no discriminating threshold |

`k_min` is the smallest number of hits with a probability of at most 1/20 when drawing up to 10 items without replacement from the population. Read the base rate, population, and expected count with the result. `filter_conformance` checks filter application, not rank quality. SKIP and DEFER do not count as PASS.

The run stops if the query or filters do not match expected-result rules. Questions changed after results were seen are held separately as `amended_post_hoc`. See the [shared search contract](../../../../../reference/scripts/tsg/RAN/formal/common/README.md#cr-search-contract) for the roles of the two search APIs and their reranking, caching, and scores.

## Parsing and KG checks

`parsingValidation` reports chunk fields, types, token counts, and strategy statistics. The KG checks link TDocs, CRs, specifications, CR packs, and TS clauses. Interpret sample checks and totals according to their recorded scope. Distinguish TS clauses excluded by design from actual omissions.

Use the applicable checks in the [design specification](design-spec/tdoc_vectordb_specs(CR).md) for fidelity of text and metadata and for final answer quality. Retrieval PASS does not complete those checks.

## Run and decide completion

```bash
python3 -B scripts/tsg/RAN/formal/RAN3/phase-8/validation/01_validate_search.py
```

Exit code 0 requires parsing status OK, at least one retrieval CQ other than SKIP or DEFER and all such CQs passing, and at least one KG check with all KG checks passing. Explicit `--skip-kg` removes the KG requirement for that run. Interpret the result in that narrower scope. An empty CQ set or initialization failure preserves the previous results and exits as failure.

Expected results are computed from the Neo4j and Qdrant state at run time. Record inputs, editions, population, and settings to compare two runs. Judge completion on this machine's current results.

- [Phase guide](README.md)
- [Parsing](step1_cr_parsing.md)
- [Loading](step2_qdrant_loading.md)
