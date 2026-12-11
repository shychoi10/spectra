# TSG_RAN Phase 9: Build and validate TR section search

**English** · [한국어](../../../../../../tsg/RAN/formal/TSG_RAN/phase-9/README.md)

## Overview

Embed section bodies from ten TSG_RAN study reports together with their TR and section titles. Qdrant collection `tsgran_tr_sections` serves semantic search. Join it to the Phase 5 Neo4j `TechnicalReport` nodes on Bolt port 7692 using `trNumber`.

1. Parse section bodies into chunks, embed them, and load the index.
2. Use the design competency questions (CQs) to check whether search retrieves expected sections.
3. Verify that Neo4j and Qdrant refer to the same ten reports.

## Data sources

| Source | Form | Use |
|---|---|---|
| Ten TR DOCX files in `ontology/input/tsg/RAN/formal/TR/TSG_RAN/{trNumber}/` | Structured by heading styles | Extract and chunk section bodies |
| Phase 5 Neo4j (7692) | Structured graph | Join release and status metadata by `trNumber` |

## Build steps

```
TSG_RAN Phase 9: TR section search
├── Step 1: Parse and chunk TRs
│   └── Extract bodies and split long sections              → 506 recorded chunks
│
├── Step 2: Load Qdrant
│   └── Embed and load tsgran_tr_sections                  → 507 points before reparse
│
└── Step 3: Validate
    ├── 01: CQ semantic search (29 active) and load integrity
    └── 02: Compare Neo4j and Qdrant (TR set, IDs, and text)
```

Counts here describe stored historical results. The collection still contained the original load after the recorded reparse. See the state after reparsing below.

## File layout

```
docs/tsg/RAN/formal/TSG_RAN/phase-9/
├── README.md                 # Phase overview
├── step1_tr_parsing.md       # Section parsing and chunking
├── step2_qdrant_loading.md   # Embedding and loading
├── step3_validation.md       # CQ validation and database comparison
└── design-spec/
    └── tr_vectordb_spec.md   # Payload, encoding, validation, and limits

scripts/tsg/RAN/formal/TSG_RAN/phase-9/
├── tr-parser/01_parse_tr_chunks.py     # Extract and chunk section bodies
├── qdrant/01_load_qdrant.py            # Embed and load tsgran_tr_sections
└── validation/
    ├── 01_validate_search.py           # CQ scoring and load integrity
    └── 02_kg_vdb_crosscheck.py         # Compare TR sets across both databases

vectordb/parsed/tr/TSG_RAN/{trNumber}/chunks.json             # Parsed chunks
vectordb/parsed/tr/TSG_RAN/parse_summary.json                  # Parser summary
logs/tsg/RAN/formal/TSG_RAN/phase-9/cq_test_dataset.json       # Reference CQ dataset
logs/tsg/RAN/formal/TSG_RAN/phase-9/cq_search_results.json     # CQ scoring results
logs/tsg/RAN/formal/TSG_RAN/phase-9/kg_vdb_crosscheck.json     # Database comparison
logs/tsg/RAN/formal/TSG_RAN/phase-9/01_parse_tr_chunks.log     # Parser log
```

## Recorded parsing results (`parse_summary.json`)

| TR | Sections | Void excluded | Containers excluded | Sections chunked | Long sections | Chunks | Annex | Introduction |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 38.805 | 25 | 0 | 11 | 14 | 0 | 14 | 0 | 1 |
| 38.807 | 48 | 1 | 6 | 41 | 0 | 41 | 0 | 0 |
| 38.811 | 152 | 0 | 37 | 115 | 1 | 130 | 2 | 0 |
| 38.845 | 13 | 0 | 2 | 11 | 0 | 11 | 1 | 0 |
| 38.848 | 46 | 0 | 9 | 37 | 0 | 37 | 1 | 1 |
| 38.882 | 13 | 0 | 2 | 11 | 0 | 11 | 5 | 0 |
| 38.893 | 11 | 0 | 2 | 9 | 0 | 9 | 0 | 1 |
| 38.912 | 156 | 0 | 32 | 124 | 0 | 124 | 1 | 0 |
| 38.913 | 83 | 8 | 9 | 66 | 0 | 66 | 0 | 0 |
| 38.914 | 69 | 0 | 6 | 63 | 0 | 63 | 0 | 1 |
| **Total** | **616** | **9** | **116** | **491** | **1** | **506** | **10** | **4** |

- Void sections have no body. Containers organize child sections but have no body of their own. Together they accounted for 125 exclusions.
- A long section exceeds 10,000 tokens. Splitting the one long section in 38.811 in blocks of around 2,000 tokens yielded 130 chunks from 115 eligible sections.
- All 506 `chunkId` values were unique.

## Load into Qdrant

| Item | Value |
|---|---|
| Collection | `tsgran_tr_sections` |
| Point count | 507 in the load before the recorded reparse, which produced 506 chunks |
| Encoder | `BAAI/bge-m3` (1024 dimensions, cosine, development host GPU) |
| Embedding input | `3GPP TR {trNumber}: {TR title}`, then `{section number} {section title}`, then body. Payload `text` stores only the original body |
| Distinct `trNumber` values | 10 |

## Validation results

### Step 3, Part 1: CQ semantic search

`cq_test_dataset.json` has 29 active and seven deferred questions. Its `expected_sections` come from section titles and structure, independently of the retrieved hits.

`match_mode` criteria:

- `prefix`: PASS if at least half of the expected sections are found among the top `recall_at` hits (default 10).
- `exact_any`: PASS if any expected section ID occurs exactly.
- `filter_check`: PASS if at least one hit is returned and every hit meets the filter. With zero hits the validator has not exercised the filter, so it records FAIL.
- `noise_check`: PASS if there are no hits or the best score is below `max_score` (default 0.3). Otherwise WARN.
- Empty queries are skipped without search.

| Category | Questions | PASS | FAIL | WARN |
|---|---:|---:|---:|---:|
| Technical keywords (1) | 8 | 8 | 0 | 0 |
| TR and keywords (2) | 4 | 4 | 0 | 0 |
| Status and release filters (3) | 3 | 3 | 0 | 0 |
| Korean queries (7) | 4 | 4 | 0 | 0 |
| Metadata filters (F) | 4 | 4 | 0 | 0 |
| Edge cases (E) | 6 | 5 | 0 | 1 |
| **Active total** | **29** | **28** | **0** | **1** |
| Deferred (4, 5, 6, kg_link, llm) | 7 | — | — | — |

`cq_search_results.json` preserves the run against the initial parse and earlier scoring rules. Those rules counted the empty CQ-E-1 as PASS without running a query. Applying current rules changes only that verdict to SKIP: 27 PASS, one SKIP, and one WARN.

CQ-E-4 was the only non-passing result under the recorded rules.

| CQ | Verdict | Details |
|---|---|---|
| **TSGTR-CQ-E-4** (noise query `!@#$%^&*()`) | WARN | Top score 0.4000 for `38.912-8.3.2.1.1`; requires strictly below `max_score` of 0.4 |

Body-only embeddings passed 26 of 29. CQ-1-2 and CQ-E-5 changed after adding title context.

| CQ | Body only | With title context |
|---|---|---|
| **TSGTR-CQ-1-2** (Ambient IoT power and energy harvesting) | FAIL, expected `38.848-5.1` rank 16, with 4.3, 6.1.3, A, and 5.9 among the leaders | PASS, `38.848-5.1` rank 4 (0.6738), with the related device-power section 6.1.1 at rank 3 |
| **TSGTR-CQ-E-5** (38.848 Introduction and Scope) | FAIL, Scope (`38.848-1`) rank 14 | PASS, Scope rank 8 (0.4559), Introduction rank 18, `prefix` recall 0.5 |
| **TSGTR-CQ-E-4** (noise) | WARN, top score 0.4747 | WARN, top score 0.4000 |

- CQ-3-3, on 6G scenarios and requirements, originally used `status = Draft` to select 38.914. After the input moved to approved edition 20.0.0, all ten reports were Completed and the filter returned no hits. The dataset correction kept 38.914 as the target and changed the outdated filter to `release = Rel-20`. Parsed `release` values confirmed that 38.914 was the only matching TR.
- The CQ-E-4 `max_score: 0.4` came from the previous 1536-dimensional space. Noise floors differ across encoders. To change the threshold, measure the current noise distribution rather than tuning for one question.
- For CQ-1-2 and CQ-E-5, the issue was the embedding input. The body of `38.848-5.1` gives power targets for Device A/B/C without repeating the topical labels, and the body of `38.848-1` omits “scope.” A single-chunk experiment with its section title raised similarity only 0.01–0.02, from 0.595 to 0.610 for `38.848-5.1`. The loader then re-embedded all chunks with TR title from Phase 5 `tr_ontology.jsonld` and section number and title. Queries and expectations stayed fixed. The answer pipeline's semantic probe reads the same collection directly, so the change affected live retrieval behavior as well as checks.

**Current exit conditions.** Return 0 when load integrity passes, active questions and observations exist, and no FAIL, UNKNOWN, or SKIP verdicts remain. WARN is permitted. Otherwise save results and return 1.

**Load integrity.** Compare the point count with the total chunks in `vectordb/parsed/tr/TSG_RAN/*/chunks.json`. Scroll the full index and check 14 required payload fields rather than sampling. The saved run matched 507 to 507 with zero missing fields; the later reparse produced 506 chunks while the index still had 507 points.

#### Korean queries

The answer pipeline handles query language separately from the validator. See the [English query policy](../../../../../capability/answer/standards/english_canonical_retrieval.md).

- **Primary path: Search in English.** The corpus and embedding inputs are English. Express search intent in English and write the final answer in the user's language. In 59 Korean-containing CQs across five WGs and TSG_RAN, English queries ranked the expected result better in 23 cases and worse in eight (details in policy §1.2).
- **Supplement: Read Korean terms from the domain glossary.** The synonym matcher in `retrieve.py` reads `korean` aliases and records matching entries as context, rather than using them as search queries.
- **Measurement: Keep the original query.** `01_validate_search.py` sends the original query to Qdrant without translation or expansion so it measures the encoder under the original input conditions.

Regression tests for the glossary path are in `scripts/capability/answer/answer_pipeline/test_retrieve.py`.

### Step 3, Part 2: Compare Neo4j and Qdrant

`02_kg_vdb_crosscheck.py` compares distinct `trNumber` values in `tsgran_tr_sections` with Neo4j `TechnicalReport.trNumber`, and verifies point IDs and bodies against the parsed chunks. It writes `logs/tsg/RAN/formal/TSG_RAN/phase-9/kg_vdb_crosscheck.json`. The stored PASS predates reparsing.

A later read-only comparison did not modify the result file. The two sets of ten reports agreed, but one indexed point (`38.811-6.7.2-017`) was absent from the reparse and 119 bodies differed, so the comparison failed.

### Recorded state after reparsing

Qdrant was not reloaded after that reparse, so 507 indexed chunks differed from the new 506 parsed chunks.

- Section 6.7.2 of 38.811 split into 16 rather than 17 pieces, leaving point `38.811-6.7.2-017` outside the parsed set.
- 119 chunk bodies differed.

The current loader updates duplicate chunk IDs and warns about points missing from the parse. `--resume` checks only IDs, so review changed text and metadata separately. See [Step 2](step2_qdrant_loading.md#reloading) for `--recreate`, including cleanup after a complete generation and handling of changed vector settings. The saved CQ verdicts and stored cross-check referenced above are from the original load.

## Main design decisions

### Define expected sections from titles

Set CQ expectations from section titles and structure before retrieval. This independent signal tests whether semantic search surfaces the identified sections.

### Preserve the observed verdicts

Changing a query or cutoff to achieve PASS would change the test rather than improve search. Retain observed FAIL and WARN outcomes with their evidence and handle language adaptation in the answer pipeline.

For CQ-1-2 and CQ-E-5 the query, expected section, and cutoff stayed fixed. The embedding input changed in the same index the answer pipeline uses.

### Include TR and section titles in embedding text

A section body by itself does not always identify its report or role. Use the same Phase 5 TR title as Neo4j from `tr_ontology.jsonld`. Keep only the original body in the `text` payload so the KG-to-VDB cross-check can still compare parsed text directly.

### Compare Neo4j and Qdrant by trNumber sets

Because the Phase 5 KG has no Section nodes, compare report numbers rather than individual sections across the two databases.

## Related documentation

- [TR search design](design-spec/tr_vectordb_spec.md)
- [Step 1: Parse and chunk TRs](step1_tr_parsing.md)
- [Step 2: Load Qdrant](step2_qdrant_loading.md)
- [Step 3: Validate](step3_validation.md)
- [Phase 5 TR ontology and trNumber join](../phase-5/README.md)
