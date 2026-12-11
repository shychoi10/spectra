# TSG_RAN Phase 9, Step 3: Validation

**English** · [한국어](../../../../../../tsg/RAN/formal/TSG_RAN/phase-9/step3_validation.md)

Two validators are available. The first checks load integrity and scores semantic retrieval with design competency questions (CQs). The second compares Neo4j, Qdrant, and parser outputs.

## ① Semantic retrieval checks with `01_validate_search.py`

### Design CQ dataset

- The reference dataset is `logs/tsg/RAN/formal/TSG_RAN/phase-9/cq_test_dataset.json` (29 active and seven deferred, 36 in total).
- `expected_sections` comes from the section-title structure, independently of the embedding search outputs.
- Seven cases are deferred across scenario_4/5/6 (TRImpact, inter-TR, and cross-database questions), `kg_link` (checked separately below), and `llm` (answer synthesis).

### Scoring rules

| `match_mode` | Criterion |
|---|---|
| `prefix` | In the top `recall_at` results (default 10), a `trSectionId` counts if it exactly matches an expected ID or is its descendant separated by a dot or hyphen. PASS requires nonempty expectations and results and at least 0.5 expected-section recall |
| `exact_any` | PASS if at least one expected ID appears exactly |
| `filter_check` | PASS if at least one result is returned and all match the filter. Zero hits do not exercise the filter and fail the check |
| `noise_check` | PASS with no results or a top score below `max_score` (default 0.3); otherwise WARN |
| `none` | SKIP |

An empty CQ query is skipped without search.

Initialization failure in Qdrant or the encoder exits with code 1. On the normal path the validator saves results, then returns 0 if load integrity passes, active CQs and observations exist, and there are no FAIL, UNKNOWN, or SKIP verdicts. WARN is permitted. Otherwise it returns 1.

### Load integrity gate

The gate checks the following before scoring.

- At least one parsed chunk exists and the number of points matches the total across `vectordb/parsed/tr/TSG_RAN/*/chunks.json`. Expected counts come from the parsed files.
- Every point has all 14 fields: `chunkId`, `trSectionId`, `trNumber`, `sectionNumber`, `sectionTitle`, `level`, `release`, `status`, `isAnnex`, `sourceFile`, `chunkIndex`, `totalChunks`, `text`, and `tokenCount`. The validator checks the entire collection.

The complete scroll count must agree with the point count. A failed integrity test is recorded in `integrityGate`; CQ scoring still runs.

### Recorded results (`cq_search_results.json`)

The saved run used the previous parse and earlier, less strict rules.

| Category | CQ | PASS | FAIL | WARN |
|---|---:|---:|---:|---:|
| scenario_1 (keyword) | 8 | 8 | 0 | 0 |
| scenario_2 (TR and keyword) | 4 | 4 | 0 | 0 |
| scenario_3 (release and status filters) | 3 | 3 | 0 | 0 |
| scenario_7 (Korean) | 4 | 4 | 0 | 0 |
| filter | 4 | 4 | 0 | 0 |
| edge | 6 | 5 | 0 | 1 |
| **Active** | **29** | **28** | **0** | **1** |

Integrity passed with 507 points, 507 parsed chunks, and zero missing fields.

- The earlier rule marked the empty query CQ-E-1 as PASS without searching. Applying the current rule to the saved outputs changes only that item to SKIP, for 27 PASS, one SKIP, and one WARN.
- The later parse had 506 chunks, different from the 507 existing points. See [recorded state after reparsing](README.md#recorded-state-after-reparsing).

### CQ-E-4: Noise-query score

CQ-E-4 (`!@#$%^&*()`) returned a top score of 0.4000 for `38.912-8.3.2.1.1`. The requirement was a score strictly below `max_score` of 0.4, so the verdict was WARN.

The threshold came from the score distribution of the previous 1536-dimensional embedding space. Normalized cosine noise floors differ by encoder and were higher with `bge-m3`. A new threshold would require measuring the noise distribution in the current space and revising the validation procedure, rather than tuning against a single CQ.

### CQ-1-2 and CQ-E-5: Title context versus body-only embeddings

These questions ask about the TR's topic or a section's role. Their expected section bodies omit those labels. For example, `38.848-5.1` presents device power targets in its body without explicitly mentioning Ambient IoT or energy harvesting. The body of `38.848-1` does not repeat the label “scope.” Body-only vectors miss information carried by report and section headings.

Adding only the section title to one expected chunk improved similarity by about 0.01–0.02 (`38.848-5.1` moved from 0.595 to 0.610). The build then reloaded all embeddings using the report title and section number and title as context. Queries, expected sections, and scoring thresholds stayed fixed.

| CQ | Body only | With title context |
|---|---|---|
| TSGTR-CQ-1-2 | FAIL, `38.848-5.1` rank 16, top 0.6775 | PASS, `38.848-5.1` rank 4 (0.6738), top 0.7314 (`38.848-A`) |
| TSGTR-CQ-E-5 | FAIL, `38.848-1` rank 14, top 0.4974 | PASS, `38.848-1` rank 8 (0.4559), `38.848-Introduction` rank 18, recall 0.5 |
| TSGTR-CQ-E-4 | WARN, top 0.4747 | WARN, top 0.4000 |

The other 26 CQs passed in both runs. The answer pipeline's semantic probe searches this same collection, so the change affects actual retrieval, not only evaluation.

Keep outcomes measured against the same queries and cutoffs. For example, CQ-E-4 remains WARN.

## ② Neo4j and Qdrant cross-check with `02_kg_vdb_crosscheck.py`

Neo4j has no Section nodes for this partition. Compare Neo4j by TR number and parser output by chunk.

| Comparison | PASS condition |
|---|---|
| `setMatch` | Qdrant's distinct `trNumber` set equals Neo4j's `TechnicalReport.trNumber` set |
| `countMatch` | Qdrant point count equals parsed chunk count |
| `parseMatch` | Zero points only in Qdrant, zero chunks only in the parse, and zero payload `text` differences |

PASS requires all three and at least one parsed chunk. Failure exits with code 1. The validator writes `logs/tsg/RAN/formal/TSG_RAN/phase-9/kg_vdb_crosscheck.json`. The saved PASS predates reparsing.

A later read-only cross-check after reparsing found the following mismatches and failed. It did not overwrite the result file.

| Comparison | Value |
|---|---|
| `trNumber` set | 10 in Qdrant and 10 in Neo4j, no differences |
| Counts | 507 points, 506 parsed chunks |
| Points only in Qdrant | 1 (`38.811-6.7.2-017`) |
| Body mismatches | 119 |

## Run the validators

```
python3 scripts/tsg/RAN/formal/TSG_RAN/phase-9/validation/01_validate_search.py
python3 scripts/tsg/RAN/formal/TSG_RAN/phase-9/validation/02_kg_vdb_crosscheck.py
```
