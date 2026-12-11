# RAN2 Phase 8 Step 3 — Validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-8/step3_validation.md)

## Results with the shared search implementation

The search unit, rank fusion, cross-encoder, raw score, and cache follow the [shared CR search contract](../../../../../reference/scripts/tsg/RAN/formal/common/README.md#cr-search-contract). These tables report search CQ and KG outcomes from the linked final native run. Interpret source parsing, Vector DB synchronization, and LLM quality within their respective evidence. SKIP and DEFER retain their original status.

Search CQ results from the native run:

| Mode | Total | PASS | FAIL | WARN | PARTIAL | SKIP | DEFER |
|---|---:|---:|---:|---:|---:|---:|---:|
| rerank | 42 | 42 | 0 | 0 | 0 | 0 | 0 |
| norerank | 42 | 42 | 0 | 0 | 0 | 0 | 0 |

KG link check results from that run:

| Mode | Total | PASS | FAIL | WARN | PARTIAL | SKIP | DEFER |
|---|---:|---:|---:|---:|---:|---:|---:|
| rerank | 5 | 4 | 0 | 1 | 0 | 0 | 0 |
| norerank | 5 | 4 | 0 | 1 | 0 | 0 | 0 |

| Mode | Current result | SHA256 |
|---|---|---|
| rerank | Native result, generated locally and excluded from the distribution: `logs/tsg/RAN/formal/RAN2/phase-8/current_native_search/rerank.json` | `f8b04f6f33766eefb3da34d8344007017a832d35600d8625bf9444c0d24cf5de` |
| norerank | Native result, generated locally and excluded from the distribution: `logs/tsg/RAN/formal/RAN2/phase-8/current_native_search/norerank.json` | `bdd6f8745cd1e454663a188500418e27d15591fb840f1baab698ab447ce96cf1` |

Recorded SHA256 digests for the run, source pins before and after it, and regression records:

| Evidence | SHA256 |
|---|---|
| Full native run | `7a0389ff083a70c8672fcdf7e0e1b861eb033c71174cb6e5d53d9d2132eac368` |
| Source pins before the run | `444afeca85737e6a862496cee26085d22f0b40b96b402fe545ee7c32912f9bef` |
| Source pins after the run | `09b95af1fa5c401234f7c6653a754e74a6a937c06a81de7ac02e30608e4da165` |
| Final result record | `1aa4bbda2406bbc59e61d15e787b31fb6477e55e0fe8252c83595c0cae79bb2f` |
| Regression check record | `130825a31240333859cf76b05936c5ac8f97a7b375b2de92605b0dc350a78bdb` |
| Final review approval | `0820955b4673975276b94db3b52c013d457dfe69d134ccf6434b3c837083b3b5` |

## Measurements from earlier inputs

Each measurement and explanation below applies to the inputs and run identified in its paragraph. For the current search API, use the common contract and native results above.

The files held 53,377 chunks: 47,421 body and 5,956 header chunks, covering 5,939 TDocs, 28 specifications, and 602 CR packs.

Common fields in metadata and parsing statistics matched. The metadata counts also matched a direct count of chunks. There were zero extra rows with duplicate IDs and zero empty effective text bodies.

Token totals sum the stored tokenCount values. They are distinct from retokenizing every chunk.

| Run mode | Result type | CQs | Observed outcomes |
| --- | --- | ---: | --- |
| rerank | Search | 42 | 2 FAIL, 40 PASS |
| rerank | KG | 5 | 4 PASS, 1 WARN |
| norerank | Search | 42 | 6 FAIL, 36 PASS |
| norerank | KG | 5 | 4 PASS, 1 WARN |

Both processes exited with code 0. A completed CQ run and a PASS on an individual CQ are separate outcomes. The run does not establish vector parity.

A separately supplied strict audit record had exit code 1. It reported the same DEL tag warnings in 12 chunks, with 12 count mismatches and zero ordering-only errors.

Local evidence excluded from the distribution: RAN2 in the five-WG chunk and stored-token measures (`logs/tsg/RAN/formal/common/phase-8/p8_measurement.json`), database and section link counts (`logs/tsg/RAN/formal/RAN2/phase-8/p8_links.json`), reranked CQ results (`logs/tsg/RAN/formal/RAN2/phase-8/cq_search_results.json`), non-reranked CQ results (`logs/tsg/RAN/formal/RAN2/phase-8/cq_norerank.json`), and the RAN2 entry from the five-WG CQ run and result checks (`logs/tsg/RAN/formal/common/phase-8/cq_run_receipt.json`).

Report parsing statistics, search CQs, and KG connections separately. At this measurement, the files held 53,377 chunks and the collection 53,373 points. IDs and text were not compared again for this generation. The stored search CQ results came from `ran2_cr_chunks` as it existed then.

## Retained criteria

The design targets remain unchanged. Section 4.2 targets 100% for metadata accuracy, KG links, type separation, and strategy splitting. Section 4.7 targets 100% for A and B, 95% for C, 90% for D, and ±10% total chunks. Section 4.10 targets 100% for TDoc, CRPack, and in-scope section linkage. Accuracy, completeness, source attribution, and absence of hallucinations in §4.11 are separate LLM answer assessments.

The design appendix baseline recorded 213,394 chunks, section mapping for 5,608 of 5,663 CRs, and inputs progressing from 8,326 to 5,721 to 5,663. The baseline bytes were retained and current measurements recorded separately.

Expected strategy counts for ST-01 through ST-04 are A 61, B 2,695, C 2,502, D 681, with ±20% tolerance. The ST-05 total is 53,372 ±10%, from 48,034 to 58,710. Earlier expectations of A 19, B 2,052, C 1,714, and D 1,079 and the range 170,000 to 220,000 predate the [parser](step1_cr_parsing.md) rule excluding unchanged sections from CRs with tracked changes. In the measured files, the 1,215 CRs with omitted sections had 25,401 chunks and the other 4,724 had 27,971 chunks. The comparable historical values of 215,674 total and 188,076 plus 27,598 for those same TDocs were not measured again. After confirming the difference came from changed parsing rules, the expected counts were updated using the newer run. RAN1 stayed within the earlier range after the same change, so its expected counts did not change. The E-01 CQ requires a score below 0.35, while the design specifies below 0.3.

> Count expectations are regression checks based on measurements and cannot establish each strategy's structure. `evaluate_strategy_check` therefore checks §4.7 S-1 and S-2 directly for each CR. A requires zero body chunks, B exactly one, and C and D at least one. Any violation produces FAIL (`shapeBroken`) regardless of total counts. The stored chunks cannot reconstruct S-3 (body count equals section count) or S-4 (body count is approximately body tokens divided by the target part size). C merges small sections into their neighbors and D splits at paragraph boundaries, forcing a split only if a paragraph exceeds HARD_MAX. The measured files had 150 C and 100 D CRs with exactly one body chunk. One D example, R2-1817386, had a single 4,910-token table paragraph.

Body token counts at measurement time ranged from 50 to 6,491, with none below 50. Missing required fields: tdocNumber 0, specNumber 0, crNumber 0, text 0. Field presence is different from metadata accuracy. No new measurement established 100% accuracy.

## CQs and stored results

| Category | Inputs |
|---|---:|
| scenario_1 | 6 |
| scenario_2 | 3 |
| scenario_3 | 3 |
| scenario_4 | 3 |
| scenario_5 | 2 |
| scenario_6 | 2 |
| scenario_7 | 3 |
| filter | 5 |
| edge | 6 |
| header_body | 4 |
| strategy | 5 |

### How judgments work

For search CQs with `match_mode = criteria_gold`, the dataset does not contain fixed answers. At runtime, the validator evaluates per-CQ criteria in `scripts/tsg/RAN/formal/common/cr_cq_gold.py` against Phase 4 CR metadata in Neo4j and header chunk payloads in Qdrant. Criteria include specification, Work Item, section, category, release, and keyword. The answer set is independent of vector similarity.

The candidate population F consists of TDocs with header chunks that satisfy the CQ filters, excluding `chunkType`. A matching title qualifies as strict. A matching title, cover-sheet Reason for change, or Summary of change qualifies as lenient. The assessment uses the lenient set and also reports the strict count.

Ranking uses one result per TDoc through `scripts/tsg/RAN/formal/common/cr_tdoc_ranking.py`. The highest ranked chunk represents each TDoc. Count lenient hits in the top 10 distinct TDocs, using 10 as the precision denominator.

The passing threshold k_min is the smallest k for which a random draw of n = min(10, |F|) different TDocs from F has probability at most 1/20 of including at least k hits. Since ranking uses distinct TDocs, the draw is without replacement. The validator computes the hypergeometric tail P[Hypergeom(|F|, |lenient|, n) ≥ k] exactly with rational arithmetic. The 1/20 is a convention rather than a parameter fit to the data. It also reports the baseline frequency p0 = |lenient| / |F|.

The answer set determines the assessment mode:

1. `criteria_precision_at_k`: PASS if lenient hits in the top 10 meet or exceed k_min, FAIL otherwise.
2. `filter_conformance`: When p0 = 1, every candidate that passes the filters is an answer. PASS requires at least one returned TDoc and every returned payload to match the CQ filters. Missing payloads fail the check. This mode measures filter conformance, separately from ranking quality.
3. `not_testable`: Applies when F is empty, p0 is zero, or the tail probability never falls to 1/20 even at the maximum possible hit count min(n, |lenient|). The result is SKIP (`skip_reason = not_testable`). The report lists these CQs separately and never counts them as PASS.

For comparison, `chunk_unit` records how many distinct TDocs and hits appear in the top 10 chunks. If the criteria for a CQ were revised after seeing results, `amended_post_hoc` records why, and the CQ is reported separately. A mismatch between the dataset's query or filter and the criteria stops evaluation.

Of 42 CQs, 25 use `criteria_gold`. The recorded validator enables `use_rerank = True`, reranks up to 500 candidate chunks with a cross-encoder, keeps the first chunk from each TDoc, and selects the top 10 distinct TDocs. `rerank_pool_size` records the number of candidate chunks. The stored results used that reranker. The pool size was 500 for all 25 criteria_gold CQs except S4-03, which had 477 filtered results. The other CQs are six `filter_only`, four `strategy_check`, two cross-retrieval checks, and `low_score`, `noise_check`, `header_higher`, `body_higher`, and `total_check`. `noise_check` records an observational PASS. `header_higher` and `body_higher` run the query separately for each chunkType and compare the top cross-encoder scores. WARN indicates the opposite type scored higher. If this rerank fails, the validator uses the highest score returned by the search for that type. Since `client.search` already reranks, this fallback score still comes from the first cross-encoder pass, not the bi-encoder. The header/body comparison requires finite valid scores from both types. An empty result or missing valid score on either side yields WARN, and a tie passes because the comparison uses `>=`. Filter outcomes and scores by type are distinct from semantic accuracy.

### Separately stored results

`logs/tsg/RAN/formal/RAN2/phase-8/cq_search_results.json` captured a run on `ran2_cr_chunks`. The same run's parsing check, `parsingValidation`, read 53,377 chunks (5,956 header and 47,421 body), 5,939 distinct TDocs, and zero missing required fields from chunk files as they existed then. ST-01 through ST-04 recorded A 59, B 2,697, C 2,502, and D 681, all PASS within tolerance. ST-05 recorded 53,377. At that time `ran2_cr_chunks` held 53,373 points, four fewer than the file chunks. The difference was attributed to the regeneration of the files and tracked for Qdrant resynchronization.

Of 42 search CQs, 41 were PASS and one FAIL, with zero WARN and SKIP. Recounts of `evaluation.status` in `searchResults` agreed with `passCount`, `failCount`, `warnCount`, `skipCount`, and `notTestableCount` in metadata. The separate KG check had four PASS and one WARN.

| CQ | Mode | Candidates | Lenient answers | p0 | k_min | Lenient hits | Strict hits | Result |
|---|---|---:|---:|---:|---:|---:|---:|---|
| S1-01 | `criteria_precision_at_k` | 5,939 | 74 | 0.0125 | 2 | 3 | 2 | PASS |
| S1-02 | `criteria_precision_at_k` | 5,939 | 149 | 0.0251 | 2 | 2 | 1 | PASS |
| S1-03 | `criteria_precision_at_k` | 5,939 | 61 | 0.0103 | 2 | 0 | 0 | FAIL |
| S1-04 | `criteria_precision_at_k` | 5,939 | 80 | 0.0135 | 2 | 3 | 0 | PASS |
| S1-05 | `criteria_precision_at_k` | 5,939 | 110 | 0.0185 | 2 | 7 | 3 | PASS |
| S1-06 | `criteria_precision_at_k` | 5,939 | 760 | 0.1280 | 4 | 5 | 5 | PASS |
| S2-01 | `criteria_precision_at_k` | 1,619 | 674 | 0.4163 | 8 | 10 | 10 | PASS |
| S2-02 | `filter_conformance` | 198 | 198 | 1.0000 | N/A | 10 | 10 | PASS |
| S2-03 | `filter_conformance` | 121 | 121 | 1.0000 | N/A | 10 | 10 | PASS |
| S3-01 | `criteria_precision_at_k` | 2,156 | 453 | 0.2101 | 5 | 8 | 8 | PASS |
| S3-02 | `filter_conformance` | 691 | 691 | 1.0000 | N/A | 10 | 10 | PASS |
| S3-03 | `criteria_precision_at_k` | 641 | 131 | 0.2044 | 5 | 6 | 1 | PASS |
| S4-01 | `criteria_precision_at_k` | 779 | 27 | 0.0347 | 2 | 4 | 0 | PASS |
| S4-02 | `criteria_precision_at_k` | 4,138 | 1,921 | 0.4642 | 8 | 10 | 10 | PASS |
| S4-03 | `filter_conformance` | 16 | 16 | 1.0000 | N/A | 10 | 10 | PASS |
| S5-01 | `filter_conformance` | 11 | 11 | 1.0000 | N/A | 10 | 10 | PASS |
| S5-02 | `filter_conformance` | 144 | 144 | 1.0000 | N/A | 10 | 10 | PASS |
| S7-01 | `criteria_precision_at_k` | 5,939 | 198 | 0.0333 | 2 | 9 | 3 | PASS |
| S7-02 | `criteria_precision_at_k` | 5,939 | 174 | 0.0293 | 2 | 9 | 1 | PASS |
| S7-03 | `criteria_precision_at_k` | 5,939 | 63 | 0.0106 | 2 | 7 | 2 | PASS |
| E-03 | `criteria_precision_at_k` | 2,156 | 210 | 0.0974 | 4 | 4 | 0 | PASS |
| E-04 | `criteria_precision_at_k` | 5,939 | 31 | 0.0052 | 2 | 2 | 1 | PASS |
| E-05 | `criteria_precision_at_k` | 5,939 | 198 | 0.0333 | 2 | 10 | 9 | PASS |
| H-03 | `criteria_precision_at_k` | 5,939 | 652 | 0.1098 | 4 | 10 | 10 | PASS |
| H-04 | `criteria_precision_at_k` | 5,939 | 652 | 0.1098 | 4 | 5 | 4 | PASS |

Of the 25 criteria_gold CQs, 19 used criteria_precision_at_k (18 PASS and one FAIL), six used filter_conformance (all PASS), and none were not_testable. Not-testable items do not count as PASS. S1-03, the one post hoc amendment, is listed separately.

The single FAIL was S1-03 in criteria_precision_at_k. It had zero lenient and strict hits, k_min 2, 5,939 candidates, and 61 lenient answers. An answer TDoc was in the 500 candidates and in the top 10 of the bi-encoder ranking but fell out of the top 10 after cross-encoder reranking. The issue was ranking rather than candidate coverage. Keep the 38.331 criterion as defined. E-01 in `low_score` passed with top_score 0.0163, below max_score 0.35. All 17 CQs outside criteria_gold passed.

S1-03 was amended after seeing results (`amended_post_hoc`). The criterion is now "MBS/multicast keyword in 38.331". The record explains that using "broadcast" alone, along with Work Item membership, admitted posSIB broadcast and UE capability CRs that listed multiple Work Items. The text now has to include MBS or multicast. Under the amended criterion it fails with zero lenient hits and k_min 2. The recorded amendment should stay separate, and the criterion should not be changed again to turn this into a pass.

The validator displays PASS / (total − SKIP − DEFER), with WARN excluded from PASS. In stored metadata, `skipCount` combines SKIP and DEFER, while `notTestableCount` counts search CQs with `skip_reason = not_testable`. Not-testable results are excluded from both numerator and denominator. criteria_gold does not produce WARN.

### Earlier method

> This record used expected TDoc lists and recall. It is not comparable to criteria_gold judgments and does not support claims about current ranking quality.

| Earlier record | Search rows | Separate KG rows | Stored parsing chunks |
|---|---|---|---:|
| `logs/common/reembedding/local-space-migration/cq-revalidation/RAN2_p8.json` | {"PASS": 40, "FAIL": 1, "WARN": 1} | {"PASS": 2, "WARN": 3} | 213,394 |

- E-01 in `logs/common/reembedding/local-space-migration/cq-revalidation/RAN2_p8.json`: {"status": "FAIL", "top_score": 0.4697, "max_score": 0.35}
- ST-02 in `logs/common/reembedding/local-space-migration/cq-revalidation/RAN2_p8.json`: {"status": "WARN", "strategy": "B", "expected": 2052, "actual": 2544, "tolerance": "1641-2463"}

The CR-to-TS check looks up section IDs, prefixes, and specification metadata. The TS-to-CR check looks up clausesAffected and reports TS tokenCount as top_score. Both are linkage checks, not tests for semantic similarity between vectors.

`cq_ndcg_results.json` is a separate LLM relevance assessment produced by `scripts/common/cq/data-quality/llm_relevance_eval.py`. It measures nDCG@10 on its own chunk-level searches and uses its own `semantic_pass_threshold` of 0.6. That threshold is not part of CQ scoring. The assessor reads recall from `evaluation.recall` in `cq_search_results.json`, which criteria_gold does not emit, so a rerun would leave recall unset. The record reports nDCG@10 0.8679, 40 of 42 above its threshold, and mean recall@10 0.0. It did not run alongside this search CQ measurement, so those values do not establish current search quality or the need for re-embedding.

## KG and TS links

The read-only lookup found CR or TDoc nodes for all 5,939 TDocs, matching nodes for all 28 specification numbers (92 nodes in total), and all 602 CR packs. No specification numbers or CR packs were missing.

Comparing 2,897 distinct file section IDs with the Phase 7 set found 1,555 exact matches, 278 with descendant prefix matches and no exact match, and 1,064 with neither. Of these, 1,970 belonged to specifications present in Phase 7 and 927 were out of scope. Definitions follow `scripts/tsg/RAN/formal/common/phase-8/direct_counts.py`. Exact means an identical `sectionId` exists in Phase 7. Prefix means no exact match, but the ID is a leading dot-delimited segment of a Phase 7 ID. In scope means the ID begins with a Phase 7 specification number followed by a hyphen. The Phase 7 set came from `vectordb/parsed/ts/RAN2/*/chunks.json` and `release-aware/release_groups.json`, rather than traversing collection payloads for this count. Their combined 4,817 points matched `ran2_ts_sections`. Independent counts through its `sectionId` and `specNumber` filters also found 1,555 exact and 1,970 in scope. These are historical counts of IDs present, not an assessment of whether the sections mean the same thing.

K-01 checks for the CR or TDoc nodes of all TDocs. K-02 counts one outcome for each specification number according to whether it has at least one matching node. K-03 sorts the section IDs for specifications in Phase 7's `ran2_ts_sections`, samples 20 using a fixed seed, and pages through descendant prefix matches when there is no exact match. Phase 7 parser functions identify excluded sections such as References, Void, and ASN.1, and the check counts them separately from missing ones. K-05 samples up to the first 10 CRs for `38.` specifications. PASS requires a nonempty sample and a `MODIFIES_SECTION` relationship for every sampled CR. K-01, K-02, and K-04 pass when there is at least one input key and every key is found. K-03 passes when at least one section remains after design exclusions and all remaining sections are found. These checks assess links rather than whether the selected section matches the change text.

The recorded KG results were K-01 5,939/5,939 PASS, K-02 28/28 PASS, K-04 602/602 PASS, K-05 10/10 PASS (1,258 excluded across WGs), and K-03 WARN. For K-03, excluding one Void section left 19 of 20 sample items, with 17 found and two missing. In total 1,970 section IDs were in scope and 927 out of scope.

## Run and exit status

```bash
python3 -B scripts/tsg/RAN/formal/RAN2/phase-8/validation/01_validate_search.py
python3 -B scripts/tsg/RAN/formal/RAN2/phase-8/validation/01_validate_search.py --skip-kg
```

Input is `logs/tsg/RAN/formal/RAN2/phase-8/cq_test_dataset.json` and results go to `cq_search_results.json` in the same directory. A completed run overwrites the prior output. An empty CQ dataset or initialization failure returns code 1 and keeps the prior output. If criteria_gold answers cannot be generated, or the query or filter differs from its criteria, the command raises an exception and writes no result. A missing chunk file records ERROR for parsing validation and the run continues. A successful run returns code 0 only if parsing is OK, at least one search CQ remains after SKIP and DEFER, every such CQ passes, and at least one KG check runs and all KG checks pass. `--skip-kg` omits the KG requirement. All other cases return code 1. criteria_gold builds its answer set at runtime from Neo4j and Qdrant, so changes to those stores may change the population and k_min even for the same dataset. Not-testable results are stored as SKIP and excluded from the denominator of valid search CQs.

`logs/tsg/RAN/formal/RAN2/phase-8/cq_search_results.json` contains the results for search CQs, parsing validation, and KG checks in `searchResults`, `parsingValidation`, and `kgResults`. The other direct counts and read-only lookups were recomputed by `scripts/tsg/RAN/formal/common/phase-8/direct_counts.py` and recorded in `logs/tsg/RAN/formal/RAN2/phase-8/direct_counts.json`. The run read chunk files one chunk at a time, used a read-only Neo4j session, and limited Qdrant to point counts, counts filtered by `chunkType`, and traversal of the Phase 7 `ran2_ts_sections` payloads. It did not remeasure quantities needing an exhaustive Qdrant CR payload traversal, such as distinct TDocs or parity of IDs and text. See the [overview](README.md), [parsing](step1_cr_parsing.md), [loading](step2_qdrant_loading.md), and [design specification](design-spec/tdoc_vectordb_specs(CR).md).

## Measurements after preserving text boundaries and recovering characters

Use this section and the connected evidence for measurements after applying the text boundary and character recovery changes. Earlier sections retain measurements of the inputs associated with their evidence files.

The 53,377 chunks had no duplicate IDs or chunks over the measured token limit. The source boundary audit, search database comparison, KG and section link checks, and both CQ modes used evidence from the same input generation.

| Run mode | Result type | CQs | Observed outcomes |
| :--- | :--- | ---: | :--- |
| rerank | Search | 42 | 40 PASS, 2 FAIL |
| rerank | KG | 5 | 4 PASS, 1 WARN |
| norerank | Search | 42 | 36 PASS, 6 FAIL |
| norerank | KG | 5 | 4 PASS, 1 WARN |

Parsing status was OK in both modes and both processes exited with code 0. Individual search CQs and KG checks retain their own statuses in the table and their outputs.

> Search CQs run with the existing dataset and criteria. Distinguish a process exit code from the judgment on each CQ. The boundary audit's retokenization, sum of stored tokenCount, search results, and KG results each measure different things. Input SHA values and execution records identify the input generation and limit the conclusions here to checks tied to these RAN changes.

Local evidence excluded from the distribution: production chunk measurements (`logs/tsg/RAN/formal/RAN2/phase-8/p8_del_c1_measurement.json`), text boundaries and applied updates (`logs/tsg/RAN/formal/RAN2/phase-8/p8_del_c1_repair.json`), KG and section links (`logs/tsg/RAN/formal/RAN2/phase-8/p8_del_c1_links.json`), search database comparison (`logs/tsg/RAN/formal/RAN2/phase-8/p8_del_c1_vdb.json`), reranked CQ results (`logs/tsg/RAN/formal/RAN2/phase-8/cq_del_c1_rerank.json`), and non-reranked CQ results (`logs/tsg/RAN/formal/RAN2/phase-8/cq_del_c1_norerank.json`).
