# Step 3 — Validate TS search, text, and links to the knowledge graph

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-7/step3_validation.md)

CQ search, text sample checks, and Phase 3 section ID comparisons verify different things. This page distinguishes stored evaluations from the read-only comparison. The review did not run the evaluation entry points or overwrite existing result files.

## Stored CQ search results

The input is 29 questions from `logs/tsg/RAN/formal/RAN1/phase-7/cq_test_dataset.json`.

| Result file | PASS | FAIL |
|-------------|------|------|
| `logs/tsg/RAN/formal/RAN1/phase-7/cq_search_results.json` (former embedding space) | 29 | 0 |
| `logs/common/reembedding/local-space-migration/cq-revalidation/RAN1_p7.json` (local embedding space) | 25 | 4 |

| Category | Questions | Former space PASS | Local space PASS |
|----------|-----------|-------------------|------------------|
| Technical keywords | 6 | 6 | 6 |
| TS filters | 4 | 4 | 4 |
| Semantic search | 4 | 4 | 3 |
| Metadata filters | 4 | 4 | 4 |
| Edge cases | 6 | 6 | 5 |
| Search questions labeled as answer quality | 5 | 5 | 3 |

The stored failures in the local space are TS-CQ-7-1, TS-CQ-E-1, TS-CQ-LLM-003, and TS-CQ-LLM-005. The two beam-management questions each scored 0.4707 at the top rank. The meaningless query returned a top score of 0.4502 against a threshold below 0.3, and the HARQ-ACK question scored 0.5796. The result file keeps at most five search hits per question, while the validator scores each question within its own `recall_at` range. The review did not run those searches again.

### Current evaluation function

| Condition | Decision |
|-----------|----------|
| Metadata-filter category | PASS if at least one result exists and all results match the specified value |
| exact_any | PASS if a result matches any expected sectionId |
| prefix | PASS at a match rate of 0.5 or higher. A match is either the exact expected ID or an ID where the expected ID is followed by a `.` or `-` boundary. An empty expected list produces UNVERIFIED_LABELS |
| none | PASS if the highest score is below max_score |
| noise_check | UNVERIFIED_LABELS, requiring manual review |
| Other modes | UNKNOWN |

The validator scores each question within its `recall_at` range and stores the top five results. Modes outside the table, such as `score_check`, are UNKNOWN. The script exits with 0 only if all questions pass. It saves the results and returns 1 if any question is FAIL, UNKNOWN, or UNVERIFIED_LABELS. If no questions are available or the client fails to initialize, it returns 1 before writing results. The table describes current behavior, while the recorded results reflect the earlier runs.

The “answer quality” category also scores search results only. `logs/tsg/RAN/formal/RAN1/phase-7/cq_ndcg_results.json` records a separate historical LLM relevance evaluation with a mean nDCG@10 of 0.8243 and 27/29 passes. This score measures rank order within the ten retrieved results, rather than the factual accuracy of generated answers. Treat the file's avg_recall_at_10=0.0 as requiring verification separate from the stored CQ results. It is not a current recall measure.

## Stored text sample checks

The source is `logs/tsg/RAN/formal/RAN1/phase-7/spot_check_results.json`. It records 40 samples with seed 42. Counting the verdicts directly gives 40 PASS and 0 WARN, FAIL, or SKIP. The split-section link summary is 45/45 OK.

The record predates the current parsing totals and does not establish consistency across all 1,169 current chunks. The review did not rerun the text sample check.

The validator extracts reference text separately from the parser's main text-reading function, but shares parts of the processing such as text-box selection and symbol-font mapping. The base similarity thresholds are 0.95 for PASS and 0.80 for WARN, with adjustments for the proportion of equations and tables. The document order and promotion of paragraphs into new sections differ slightly from the parser. How independent the check is and what it covers are separate questions.

For tables and figures, the comparison includes OMML text and text from preprocessed equation objects in captions, just as it does for body text.
Captions with equations count toward both equation presence and the paragraph count. `--wg` applies the same validator to the selected working group from RAN1 through RAN5.
It groups the samples by document and reuses one DOCX at a time. For specifications split across several files, the check resolves repeated section numbers using the `sourceFiles` order and the `-dupN` suffix.

## Read-only comparison of KG section IDs

At the time of the comparison, `vectordb/parsed/ts/RAN1/` contained 822 distinct section IDs selected for chunking, and `ontology/output/tsg/RAN/formal/instances/phase-3/RAN1/release-aware/sections.jsonld` contained 3,949 distinct section IDs. An exact comparison of these sets produced no direct matches. The 825 distinct Qdrant section IDs likewise produced no direct matches.

Phase 7 uses `{specNumber}-{sectionNumber}`, while release-aware Phase 3 uses `{specNumber}-Rel-{N}-{sectionNumber}`. The earlier figures compare these IDs directly. They come from reading JSON-LD and Qdrant, rather than a comparison of all Neo4j nodes and properties. The review kept the ID rules unchanged.

The FAIL result with 0/822 in `logs/tsg/RAN/formal/RAN1/phase-7/kg_connection_results.json` was recorded when the Phase 3 section count was 3,942. The read-only comparison above also found zero matches with a different Phase 3 count. The validator builds a KG ID from `specNumber` and `release` in the latest-edition chunk file on disk plus the section component. It requires that exact ID in the same release-aware JSON-LD used by the loader. An existing release-aware ID remains unchanged. Another TS or release, or a prefix match, cannot stand in for an exact match. A base ID without release metadata, a malformed or duplicated chunk ID, or contradictory explicit metadata fails the check. An old array input can be checked only if the IDs already include releases. A truly empty input fails. A missing Phase 3 file means the script won't write a new result. Anything other than PASS continues to return exit code 1. This review did not measure the whole-corpus match rate with this method.

## Check the chunk limits

The current parser splits sections above HARD_MAX using the actual encoder token count. It stores that count in `tokenCount`. The primary loader recalculates the count from the text it will store. Interpret existing chunk counts according to the method used to produce them. The review did not remeasure the Qdrant text.

## Commands and result locations

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-7/validation/01_validate_search.py --collection ran1_ts_sections
python3 scripts/tsg/RAN/formal/RAN1/phase-7/validation/02_spot_check_text.py --seed 42
python3 scripts/tsg/RAN/formal/RAN1/phase-7/validation/03_validate_kg_connection.py
```

The commands write cq_search_results.json, spot_check_results.json, and kg_connection_results.json in the same Phase 7 log directory. In particular, the first command overwrites the stored CQ results for the former embedding space. The review left the commands unrun.

## Related pages

- [Overview](README.md)
- [Parsing](step1_ts_parsing.md)
- [Loading](step2_qdrant_loading.md)
- [Design](design-spec/tdoc_vectordb_specs(TS).md)
