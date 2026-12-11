# Phase 9: TSG_RAN TR vector index and competency-question validation

**English** · [한국어](../../../../../../../tsg/RAN/formal/TSG_RAN/phase-9/design-spec/tr_vectordb_spec.md)

Input, chunk, and evaluation counts refer to the development build. Your results depend on the chosen TRs and encoder. Check them with the [Phase 9 procedure](../README.md).

## Step 1: Domain and scope

### 1.1 Domain

Embed section bodies from the ten TSG_RAN study TRs together with their report and section titles. Load the vectors into Qdrant collection `tsgran_tr_sections` and validate semantic search recall against the competency questions (CQs).

### 1.2 Join to the knowledge graph

Join the Phase 5 `TechnicalReport` graph on Bolt port 7692 by `trNumber`. The KG has no Section nodes for this target, so retrieval joins at the report level. The additional collection reuses the existing ontology.

---

## Step 2: Chunking rules

- Identify sections from styles, numbers, and document order. Use the closest existing numeric ancestor to reconstruct the tree. Exclude Container and Void sections without body text. See [hierarchy and document order](../step1_tr_parsing.md#hierarchy-and-document-order) for how numbers and body-style headings are recovered.
- Split a section exceeding 10,000 tokens into chunks of about 2,000 tokens, with roughly 100 tokens of overlap. This can yield more chunks than eligible sections.
- The recorded parse had 616 sections. Excluding nine Void and 116 Container sections left 491 eligible sections. Splitting one large section in 38.811 produced **506 chunks in total** with zero duplicate IDs.

---

## Step 3: Payload schema with 14 required fields

Each point must contain all the following fields. The load integrity check in Step 5.3 confirms that none are missing.

| Field | Meaning |
|---|---|
| `chunkId` | Unique chunk ID (`{trSectionId}-NNN`) |
| `trSectionId` | `{trNumber}-{sectionNumber}`, for example `38.811-4.7` or `38.882-A.2` |
| `trNumber` | Report number and KG join key |
| `sectionNumber` / `sectionTitle` / `level` | Section identity and hierarchy |
| `release` / `status` | Aligned with the Phase 5 KG |
| `isAnnex` | Whether this is an annex |
| `sourceFile` / `chunkIndex` / `totalChunks` | Traceability |
| `text` / `tokenCount` | Body text and token count |

---

## Step 4: Embedding contract

| Setting | Value |
|---|---|
| Model | Collection registration in `embedding_registry.py`. The default is `BAAI/bge-m3` (1024 dimensions, cosine) |
| Runtime | Local encoder on the development host's GPU following [AGENTS.md §1.2](../../../../../../reference/AGENTS.md), with no language model synthesis or judgment calls |
| Input text | `3GPP TR {trNumber}: {trTitle}`, followed by `{sectionNumber} {sectionTitle}` and body. Read `trTitle` from the `TechnicalReport` node in the Phase 5 `tr_ontology.jsonld` and stop the load if it is missing |
| Payload `text` | Original section body, without the title lines |

---

## Step 5: Competency-question validation contract

### 5.1 Dataset

- The reference input is `logs/tsg/RAN/formal/TSG_RAN/phase-9/cq_test_dataset.json`, with 29 active and seven deferred items, 36 in total.
- `expected_sections` comes from section headings and structure, independent of the embedding search results. See [AGENTS.md §0.5](../../../../../../reference/AGENTS.md) for separation of evidence.
- Deferred: scenario_4 (TRImpact is loaded and verified in Phase 5, not in this Qdrant retrieval test); scenario_5 and scenario_6 (inter-TR and cross-database questions not implemented in this KG); `kg_link` (run `02_kg_vdb_crosscheck.py` separately); and `llm` (synthesis by an approved agent).

### 5.2 Scoring contract shared with RAN2 Phase 9

| `match_mode` | Criterion |
|---|---|
| `prefix` | A found ID equals the expected one or is its descendant separated by a dot or hyphen. Recall is hits divided by the count of expected sections. PASS requires expected sections and results, and recall of at least 0.5 |
| `exact_any` | PASS if at least one expected ID is an exact match |
| `filter_check` | PASS if there is at least one hit and all results satisfy the filter. Otherwise FAIL |
| `noise_check` | Evaluate noise suppression with `max_score` |
| `none` | SKIP |

### 5.3 Load integrity

PASS requires at least one parsed chunk, the chunk count matching `pointsCount`, the complete scroll count matching `pointsCount`, and all 14 fields on every point. The validator records the outcome in `integrityGate` and scores the CQs as well. A CQ with an empty query is recorded as SKIP.

### 5.4 Exit conditions and recorded evaluation

- The current CLI returns 0 if integrity passes, active CQs and actual observations exist, and FAIL, UNKNOWN, and SKIP counts are zero. WARN is allowed. Otherwise the CLI saves outcomes and returns 1.
- The recorded last run passed **28 of 29 active items (96.6%)**, with one WARN (CQ-E-4). It used local `bge-m3`, the input text defined in Step 4, and the collection before reparsing. Body-only embeddings passed 26 of 29, with CQ-1-2 and CQ-E-5 failing. See the [phase overview](../README.md) and [validation guide](../step3_validation.md) for the detailed measurements and current checks.
- Keep observed failures rather than changing queries or tuning thresholds to turn them into passes. The `max_score` for CQ-E-4 came from the earlier space's similarity distribution. Follow [AGENTS.md §3.1](../../../../../../reference/AGENTS.md) to reassess evidence, the current design, runtime code, measurements, and impacts. Verify changes with remeasurement, counterexamples, and regression checks. Clarifying the procedure leaves historical criteria, verdicts, and values unchanged.
- **Separate work queries from measurement inputs.** Real answer sessions express search intent as an English query (PRIMARY). The Korean glossary expansion in `retrieve.py` records terminology context (FLOOR). `01_validate_search.py` uses each original CQ query to measure search under declared input conditions (MEASUREMENT). See the [English query policy](../../../../../../capability/answer/standards/english_canonical_retrieval.md).

See the [phase overview](../README.md) and [Step 3](../step3_validation.md) for the detailed results.
